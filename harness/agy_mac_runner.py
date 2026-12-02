#!/usr/bin/env python3
"""ハーネスB の Mac 側ランナー: agy を2条件で実測し、共通スキーマJSONを返す。

このスクリプトは Mac 上で実行する前提（agy 本体とログイン済みセッションが
Mac にしか無い）。VM 側の `agy_compare.measure_live()` が uradori 一式を
Mac へ同期し、SSH 経由でこのスクリプトを起動して stdout の JSON を受け取る。
Mac 単体で直接実行してもよい（その場合は結果JSONが stdout に出る）。

条件:
  - Orchestrator (Neon): --model gemini-pro-orchestrator-neon
  - Neon単体:            --model gemini-4-neon-high（--single-model で変更可）

usage の解釈（agy --output-format json の usage フィールド）:
  - input_tokens を入力トークン合計とみなす
  - cache_read_tokens はそのうちキャッシュから読まれた分（部分集合）とみなす
  - よって無キャッシュ入力 = input_tokens - cache_read_tokens
  この解釈は Gemini API の usageMetadata（promptTokenCount が総量、
  cachedContentTokenCount が部分集合）と同じ構造を仮定している。
  2026-12-02 の疎通プローブ（単一ターン・cache_read_tokens=0）では
  どちらの解釈でも同じ値になるため、複数ターン実行での検証を継続する。

権限: 計測タスクはファイル作成とテスト実行を含むため、使い捨ての
一時ディレクトリ内で --dangerously-skip-permissions を付けて実行する。
作業ディレクトリは条件ごとに新規作成し、終了後に削除する。
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone, timedelta
from pathlib import Path

JST = timezone(timedelta(hours=9))
DEFAULT_AGY = str(Path.home() / ".local" / "bin" / "agy")
ORCHESTRATOR_MODEL = "gemini-pro-orchestrator-neon"
SINGLE_MODEL = "gemini-4-neon-high"
TASK = (
    "Pythonで四則演算を行う計算モジュール calculator.py と、そのテスト "
    "test_calculator.py を作成してください。除算のゼロ除算は例外にしてください。"
    "作成したらテストを実行して、結果を報告してください。"
)
TASK_SUMMARY = "計算モジュール＋テスト作成（同一指示を各条件1回）"
TIMEOUT_SEC = 660


def extract_metrics(payload: dict) -> dict:
    """agy の JSON 出力1件から共通スキーマの metrics を組み立てる。"""
    usage = payload.get("usage") or {}
    total_input = int(usage.get("input_tokens") or 0)
    cache_read = int(usage.get("cache_read_tokens") or 0)
    uncached = max(total_input - cache_read, 0)
    duration = payload.get("duration_seconds")
    return {
        "total_input_tokens": total_input,
        "cache_read_input_tokens": cache_read,
        "uncached_input_tokens": uncached,
        "uncached_ratio_pct": (
            round(uncached / total_input * 100, 1) if total_input else None
        ),
        "output_tokens": int(usage.get("output_tokens") or 0),
        "duration_sec": round(duration, 1) if duration else None,
    }


def run_agy(agy_bin: str, model: str, task: str, workdir: str) -> dict:
    cmd = [
        agy_bin,
        "-p", task,
        "--model", model,
        "--output-format", "json",
        "--dangerously-skip-permissions",
        "--print-timeout", "600s",
    ]
    proc = subprocess.run(
        cmd,
        cwd=workdir,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=TIMEOUT_SEC,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"agy exited {proc.returncode} (model={model}): "
            f"{proc.stderr.strip()[:500]}"
        )
    # stdout の最終行が結果JSON（進捗行が混ざる場合に備えて後ろから探す）
    for line in reversed(proc.stdout.strip().splitlines()):
        line = line.strip()
        if line.startswith("{"):
            payload = json.loads(line)
            if payload.get("status") == "SUCCESS":
                return payload
            raise RuntimeError(
                f"agy status={payload.get('status')} (model={model}): "
                f"{str(payload)[:500]}"
            )
    raise RuntimeError(f"agy の出力に結果JSONがありません (model={model})")


def build_conclusion(orchestrator: dict, neon_single: dict) -> list[str]:
    conclusion = []
    o_total = orchestrator.get("total_input_tokens")
    n_total = neon_single.get("total_input_tokens")
    if o_total and n_total:
        conclusion.append(
            f"入力トークン合計は Orchestrator {o_total:,} に対し "
            f"Neon単体 {n_total:,} で、約 {o_total / n_total:.2f} 倍だった。"
        )
    o_ratio = orchestrator.get("uncached_ratio_pct")
    n_ratio = neon_single.get("uncached_ratio_pct")
    if o_ratio is not None and n_ratio is not None:
        conclusion.append(
            f"無キャッシュ割合は Orchestrator {o_ratio}% vs "
            f"Neon単体 {n_ratio}%。"
        )
    return conclusion


def measure(agy_bin: str, single_model: str, task: str) -> dict:
    conditions = []
    for name, model in [
        ("Orchestrator (Neon)", ORCHESTRATOR_MODEL),
        ("Neon単体", single_model),
    ]:
        workdir = tempfile.mkdtemp(prefix="uradori-agy-")
        try:
            payload = run_agy(agy_bin, model, task, workdir)
        finally:
            shutil.rmtree(workdir, ignore_errors=True)
        conditions.append({"name": name, "metrics": extract_metrics(payload)})
    agy_version = subprocess.run(
        [agy_bin, "--version"], capture_output=True, text=True, timeout=30,
    ).stdout.strip()
    return {
        "kit": "uradori",
        "version": "0.1.0",
        "harness": "agy-compare",
        "title": "Antigravity Orchestrator vs Neon単体 実測",
        "measured_at": datetime.now(JST).isoformat(timespec="seconds"),
        "source": "live",
        "source_note": (
            f"Mac の Antigravity CLI (agy {agy_version}) で実測。"
            f"モデル: Orchestrator={ORCHESTRATOR_MODEL} / "
            f"Neon単体={single_model}。"
            "usage の input_tokens を入力合計、cache_read_tokens を"
            "そのキャッシュ読取分として集計。"
        ),
        "task": TASK_SUMMARY,
        "conditions": conditions,
        "conclusion": build_conclusion(
            conditions[0]["metrics"], conditions[1]["metrics"]
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--agy", default=DEFAULT_AGY)
    parser.add_argument("--single-model", default=SINGLE_MODEL)
    parser.add_argument("--task", default=TASK)
    args = parser.parse_args()
    try:
        result = measure(args.agy, args.single_model, args.task)
    except Exception as exc:  # 失敗理由を正直に返す（数字は作らない）
        print(json.dumps(
            {"error": f"{type(exc).__name__}: {exc}"}, ensure_ascii=False))
        return 1
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
