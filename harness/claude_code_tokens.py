#!/usr/bin/env python3
"""測定ハーネスA: Claude Code のトークン消費を条件別に実測する。

同じ短いタスクを4条件で実行し、入力トークン等の実測値を共通JSON
スキーマで記録する。

- 既定起動
- --tools ""（ツール定義なし）
- CLAUDE.md あり（約1,000字のプロジェクトメモを置いた作業dir）
- MCPサーバー 1個のみ接続（Claude Code 自身の `mcp serve` を
  --strict-mcp-config で単独接続）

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
VERSION = "0.2.0"

# CLAUDE.md 条件で置くプロジェクトメモ。本文は測定条件の一部なので
# コードに固定し、誰が測っても同じ文面になるようにする（約1,000字）。
CLAUDE_MD_TEXT = """# プロジェクトメモ（測定用の固定文）

## このプロジェクトについて
社内向け在庫管理ツールの開発リポジトリ。Python 3.12 と FastAPI で実装し、データベースは PostgreSQL 16 を使う。フロントエンドは TypeScript + React で、ビルドは Vite。開発環境は Docker Compose で統一し、本番は AWS ECS にデプロイする。

## よく使うコマンド
- 起動: `docker compose up -d`
- テスト: `pytest -q`（カバレッジ 80% 以上を維持する）
- 型チェック: `mypy src/`
- Lint: `ruff check .` と `ruff format .`
- マイグレーション: `alembic upgrade head`

## コーディング規約
- 関数は型ヒント必須。戻り値の型も省略しない
- 例外は握りつぶさず、必ずログに残してから再送出するか、呼び出し側で処理する
- SQL は ORM 経由を原則とし、生 SQL はレビュー必須
- 秘密情報（API キー、パスワード）は環境変数から読み、コードに直書きしない
- コミットメッセージは「種別: 要約」の形式（例: `feat: 在庫一覧に絞り込みを追加`）

## ディレクトリ構成
- `src/api/` ルーターとリクエスト／レスポンスのスキーマ
- `src/domain/` ドメインロジック（フレームワークに依存しない）
- `src/infra/` DB・外部 API クライアント
- `tests/` テストコード（`src/` と同じ階層構造を保つ）

## レビューの観点
- 変更には必ずテストを付ける。バグ修正は再現テストから書く
- 公開 API の後方互換を壊す変更は事前に相談する
- パフォーマンスに影響する変更は計測結果を PR に貼る

## 困ったとき
- 依存関係の不具合はまず公式ドキュメントと変更履歴を確認する
- 再現しない不具合は、環境差分（OS、ランタイム版本、環境変数）を洗い出してから相談する
- 本番障害時は機能追加を止め、復旧と原因の切り分けを最優先にする
"""


def build_mcp_config() -> dict:
    """MCP条件用の --mcp-config 中身。

    測るのは「MCPサーバーを1個つなぐとツール定義がどれだけ増えるか」
    なので、サーバー自体は追加インストール不要な Claude Code 自身の
    `mcp serve` を使う。
    """
    return {
        "mcpServers": {
            "claude-code": {"command": str(CLAUDE_BIN), "args": ["mcp", "serve"]}
        }
    }


CONDITIONS = [
    {"name": "既定起動", "extra_args": []},
    {"name": '--tools ""（ツールなし）', "extra_args": ["--tools", ""]},
    {
        "name": "CLAUDE.md あり（約1,000字）",
        "extra_args": [],
        "files": {"CLAUDE.md": CLAUDE_MD_TEXT},
    },
    {
        "name": "MCPサーバー 1個のみ接続（claude mcp serve）",
        "extra_args": [],
        "mcp_config": True,
    },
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
    payload = json.loads(proc.stdout)
    if payload.get("is_error"):
        # 認証切れ等は終了コード0でも result にエラーが入る。数字が
        # ゼロのまま「実測」として記録される事故を防ぐため、ここで
        # 明示的に失敗させる（2026-12-03 の実測試行で実際に踏んだ）。
        raise RuntimeError(f"claude reported an error: {payload.get('result')}")
    return payload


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


def build_conclusion(conditions: list[dict]) -> list[str]:
    """条件リスト（name + metrics）から結論文を作る純関数。"""
    conclusion = []
    by_name = {c["name"]: c["metrics"]["total_input_tokens"] for c in conditions}
    base = by_name.get("既定起動")
    tools_off = by_name.get('--tools ""（ツールなし）')
    if base and tools_off:
        ratio = base / tools_off
        conclusion.append(
            f"入力トークン合計は既定 {base:,} に対し --tools \"\" は {tools_off:,}。"
            f"ツール定義を外すと約 {ratio:.2f} 倍ぶんの入力が減った。"
        )
    if base:
        for cond in conditions:
            name = cond["name"]
            if name in ("既定起動", '--tools ""（ツールなし）'):
                continue
            total = cond["metrics"]["total_input_tokens"]
            delta = total - base
            sign = "+" if delta >= 0 else ""
            conclusion.append(
                f"{name} では入力トークン合計 {total:,}（既定比 {sign}{delta:,}）。"
            )
    return conclusion


def _prepare_condition_dir(cond: dict, parent: Path, index: int) -> tuple[Path, list[str]]:
    """条件ごとの作業dirを用意し、(dir, 追加CLI引数) を返す。"""
    workdir = parent / f"cond{index}"
    workdir.mkdir()
    extra_args = list(cond.get("extra_args", []))
    for name, content in cond.get("files", {}).items():
        (workdir / name).write_text(content, encoding="utf-8")
    if cond.get("mcp_config"):
        config_path = workdir / "mcp.json"
        config_path.write_text(
            json.dumps(build_mcp_config(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        # 他のユーザー設定サーバーを混ぜず、対象の1個だけを測る。
        extra_args += ["--mcp-config", str(config_path), "--strict-mcp-config"]
    return workdir, extra_args


def measure() -> dict:
    if not CLAUDE_BIN.exists():
        raise FileNotFoundError(f"Claude Code CLI が見つかりません: {CLAUDE_BIN}")
    conditions = []
    # プロジェクト文脈（CLAUDE.md等）の影響を避けるため空の一時dirで
    # 実行する（CLAUDE.md条件だけが、条件の一部として意図的に置く）。
    with tempfile.TemporaryDirectory(prefix="uradori-") as tmp:
        for index, cond in enumerate(CONDITIONS):
            workdir, extra_args = _prepare_condition_dir(cond, Path(tmp), index)
            payload = run_claude(extra_args, str(workdir))
            conditions.append(
                {"name": cond["name"], "metrics": extract_metrics(payload)}
            )
    return {
        "kit": "uradori",
        "version": VERSION,
        "harness": "claude-code-tokens",
        "title": "Claude Code 起動条件別の入力トークン実測",
        "measured_at": datetime.now(JST).isoformat(timespec="seconds"),
        "source": "live",
        "source_note": "このマシンで Claude Code CLI を実際に実行して取得",
        "task": TASK,
        "conditions": conditions,
        "conclusion": build_conclusion(conditions),
    }


def main() -> int:
    out_dir = Path(__file__).resolve().parent.parent / "results"
    out_dir.mkdir(exist_ok=True)
    try:
        result = measure()
    except Exception as exc:  # 失敗理由を正直に残す
        fail = {
            "kit": "uradori",
            "version": VERSION,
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
