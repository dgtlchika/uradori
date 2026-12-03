#!/usr/bin/env python3
"""uradori（裏取り）— AI実測キット CLI。

使い方:
  python3 uradori.py run claude-code   # ハーネスA: Claude Code トークン計測（実測）
  python3 uradori.py run agy-sample    # ハーネスB: agy比較（2026-12-01実測サンプル）
  python3 uradori.py run agy-live      # ハーネスB: Mac の agy でその場で実測
  python3 uradori.py report <結果JSON>  # 既存の測定JSONからレポート生成
  python3 uradori.py diff <旧JSON> <新JSON>  # 2回の測定を比べて比較レポート生成

測定結果JSONは results/ に、レポート (HTML/PNG) も results/ に出力する。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from harness import agy_compare, claude_code_tokens  # noqa: E402
from report.diff import build_diff  # noqa: E402
from report.render import write_report  # noqa: E402

RESULTS = ROOT / "results"


def _emit(result: dict, stem: str) -> int:
    RESULTS.mkdir(exist_ok=True)
    json_path = RESULTS / f"{stem}.json"
    json_path.write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    out = write_report(result, RESULTS, stem)
    print(f"結果JSON: {json_path}")
    print(f"レポートHTML: {out['html']}")
    print(f"レポートPNG: {out['png'] if out['png'] else '（生成できませんでした）'}")
    return 0


def main(argv: list[str]) -> int:
    if len(argv) >= 3 and argv[1] == "run" and argv[2] == "claude-code":
        return _emit(claude_code_tokens.measure(), "claude_code_tokens_latest")
    if len(argv) >= 3 and argv[1] == "run" and argv[2] == "agy-sample":
        return _emit(agy_compare.measure(), "agy_compare_sample")
    if len(argv) >= 3 and argv[1] == "run" and argv[2] == "agy-live":
        return _emit(agy_compare.measure_live(), "agy_compare_latest")
    if len(argv) >= 4 and argv[1] == "diff":
        old = json.loads(Path(argv[2]).read_text(encoding="utf-8"))
        new = json.loads(Path(argv[3]).read_text(encoding="utf-8"))
        return _emit(build_diff(old, new), Path(argv[3]).stem + "_diff")
    if len(argv) >= 3 and argv[1] == "report":
        result = json.loads(Path(argv[2]).read_text(encoding="utf-8"))
        return _emit(result, Path(argv[2]).stem + "_report")
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
