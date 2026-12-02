#!/usr/bin/env python3
"""測定ハーネスA: Claude Code のトークン消費を条件別に実測する。

同じ短いタスクを「既定起動」と「--tools ""（ツール定義なし）」の2条件で
実行し、入力トークン等の実測値を共通JSONスキーマで記録する。

Claude Code CLI の `--output-format json` が返す usage を正とする。
実行できない場合は例外をそのまま上げ、呼び出し側が理由を記録する
（数字を捏造しない）。
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from datetime import datetime, timezone, timedelta
from pathlib import Path

JST = timezone(timedelta(hours=9))
CLAUDE_BIN = Path.home() / ".local" / "bin" / "claude"
TASK = "1たす1の答えを、数字だけで返してください。"
TIMEOUT_SEC = 240

CONDITIONS = [
    {"name": "既定起動", "extra_args": []},
    {"name": '--tools ""（ツールなし）', "extra_args": ["--tools", ""]},
]


def run_claude(extra_args: list[str], workdir: str) -> dict:
    cmd = [str(CLAUDE_BIN), "-p", TASK, "--output-format", "json", *extra_args]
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
            f"claude exited {proc.returncode}: {proc.stderr.strip()[:500]}"
        )
    return json.loads(proc.stdout)


def extract_metrics(payload: dict) -> dict:
    usage = payload.get("usage") or {}
    input_tokens = int(usage.get("input_tokens") or 0)
    cache_creation = int(usage.get("cache_creation_input_tokens") or 0)
    cache_read = int(usage.get("cache_read_input_tokens") or 0)
    duration_ms = payload.get("duration_ms")
    return {
        "input_tokens": input_tokens,
        "cache_creation_input_tokens": cache_creation,
        "cache_read_input_tokens": cache_read,
        "total_input_tokens": input_tokens + cache_creation + cache_read,
        "output_tokens": int(usage.get("output_tokens") or 0),
        "total_cost_usd": payload.get("total_cost_usd"),
        "duration_sec": round(duration_ms / 1000, 1) if duration_ms else None,
    }


def measure() -> dict:
    if not CLAUDE_BIN.exists():
        raise FileNotFoundError(f"Claude Code CLI が見つかりません: {CLAUDE_BIN}")
    conditions = []
    # プロジェクト文脈（CLAUDE.md等）の影響を避けるため空の一時dirで実行する
    with tempfile.TemporaryDirectory(prefix="uradori-") as workdir:
        for cond in CONDITIONS:
            payload = run_claude(cond["extra_args"], workdir)
            conditions.append(
                {"name": cond["name"], "metrics": extract_metrics(payload)}
            )
    base = conditions[0]["metrics"]["total_input_tokens"]
    other = conditions[1]["metrics"]["total_input_tokens"]
    conclusion = []
    if base and other:
        ratio = base / other
        conclusion.append(
            f"入力トークン合計は既定 {base:,} に対し --tools \"\" は {other:,}。"
            f"ツール定義を外すと約 {ratio:.2f} 倍ぶんの入力が減った。"
        )
    return {
        "kit": "uradori",
        "version": "0.1.0",
        "harness": "claude-code-tokens",
        "title": "Claude Code 起動条件別の入力トークン実測",
        "measured_at": datetime.now(JST).isoformat(timespec="seconds"),
        "source": "live",
        "source_note": "このマシンで Claude Code CLI を実際に実行して取得",
        "task": TASK,
        "conditions": conditions,
        "conclusion": conclusion,
    }


def main() -> int:
    out_dir = Path(__file__).resolve().parent.parent / "results"
    out_dir.mkdir(exist_ok=True)
    try:
        result = measure()
    except Exception as exc:  # 失敗理由を正直に残す
        fail = {
            "kit": "uradori",
            "version": "0.1.0",
            "harness": "claude-code-tokens",
            "measured_at": datetime.now(JST).isoformat(timespec="seconds"),
            "source": "failed",
            "error": f"{type(exc).__name__}: {exc}",
        }
        path = out_dir / "claude_code_tokens_failed.json"
        path.write_text(json.dumps(fail, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"測定失敗: {fail['error']}\n記録先: {path}", file=sys.stderr)
        return 1
    stamp = datetime.now(JST).strftime("%Y%m%d")
    path = out_dir / f"claude_code_tokens_{stamp}.json"
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"測定完了: {path}")
    for cond in result["conditions"]:
        m = cond["metrics"]
        print(f"  {cond['name']}: 入力合計 {m['total_input_tokens']:,} tok / "
              f"コスト ${m['total_cost_usd']} / {m['duration_sec']}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
