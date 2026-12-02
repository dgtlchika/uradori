#!/usr/bin/env python3
"""レポートUI: 測定JSON → HTMLレポート（＋PNG比較表画像）。

デザインはデジタル地下室の表画像と同系のクリーム／ゴールド。
PNG化は WeasyPrint ＋ pdftoppm を使う。WeasyPrint を実行する Python は
環境変数 URADORI_PDF_PYTHON で指定でき、未指定なら現在のインタプリタを使う。
PNGが作れない環境でも HTML は正として生成される（任意機能として分離）。
"""
from __future__ import annotations

import html
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PDF_PYTHON = Path(os.environ.get("URADORI_PDF_PYTHON", sys.executable))

METRIC_ORDER = [
    "total_input_tokens",
    "input_tokens",
    "cache_creation_input_tokens",
    "cache_read_input_tokens",
    "uncached_input_tokens",
    "uncached_ratio_pct",
    "output_tokens",
    "total_cost_usd",
    "duration_sec",
]

METRIC_LABELS = {
    "total_input_tokens": "入力トークン合計",
    "input_tokens": "入力トークン（非キャッシュ）",
    "cache_creation_input_tokens": "キャッシュ作成トークン",
    "cache_read_input_tokens": "キャッシュ読取トークン",
    "uncached_input_tokens": "無キャッシュ入力（絶対量）",
    "uncached_ratio_pct": "無キャッシュ割合 (%)",
    "output_tokens": "出力トークン",
    "total_cost_usd": "コスト (USD)",
    "duration_sec": "かかった時間 (秒)",
}

CSS = """
@page { size: 1080px 1350px; margin: 0; }
* { box-sizing: border-box; }
body {
  margin: 0; width: 1080px; height: 1350px;
  padding: 54px 60px;
  background: #f6eeda;
  color: #3b2d16;
  font-family: "Noto Sans CJK JP", "Hiragino Sans", sans-serif;
}
.brand { color: #a97e12; font-size: 24px; font-weight: 700; letter-spacing: 2px; }
h1 { font-size: 42px; line-height: 1.3; margin: 10px 0 14px; }
.meta { font-size: 21px; color: #6d5a2e; line-height: 1.6; margin-bottom: 26px; }
.meta b { color: #3b2d16; }
table { width: 100%; border-collapse: collapse; background: #fffdf6;
        box-shadow: 0 2px 10px rgba(90, 70, 20, .18); }
th, td { padding: 15px 16px; font-size: 24px; border-bottom: 1px solid #e7d9ae; }
thead th { background: #7a5c14; color: #fdf6dd; text-align: right; }
thead th:first-child { text-align: left; }
tbody th { text-align: left; font-weight: 600; }
tbody td { text-align: right; font-variant-numeric: tabular-nums; }
tbody tr:nth-child(even) { background: #f4ead0; }
td.ratio { color: #a97e12; font-weight: 700; }
.conclusion { margin-top: 30px; background: #fffdf6; border-left: 10px solid #c9a227;
              padding: 22px 28px; box-shadow: 0 2px 10px rgba(90, 70, 20, .15); }
.conclusion h2 { font-size: 26px; margin: 0 0 10px; color: #7a5c14; }
.conclusion ul { margin: 0; padding-left: 26px; font-size: 23px; line-height: 1.65; }
.footer { margin-top: 28px; font-size: 19px; color: #8a743f; }
"""


def format_value(key: str, value) -> str:
    if value is None:
        return "—"
    if key == "total_cost_usd":
        return f"${value:,.4f}"
    if isinstance(value, float):
        return f"{value:,.1f}"
    if isinstance(value, int):
        return f"{value:,}"
    return str(value)


def _ratio(a, b) -> str:
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and b:
        return f"{a / b:.2f} 倍"
    return "—"


def render_html(result: dict) -> str:
    conditions = result.get("conditions", [])
    metric_keys = [
        k for k in METRIC_ORDER
        if any(k in c.get("metrics", {}) for c in conditions)
    ]
    two = len(conditions) == 2

    head_cells = "".join(
        f"<th>{html.escape(c['name'])}</th>" for c in conditions
    )
    if two:
        head_cells += "<th>比（左÷右）</th>"

    rows = []
    for key in metric_keys:
        label = METRIC_LABELS.get(key, key)
        values = [c.get("metrics", {}).get(key) for c in conditions]
        cells = "".join(
            f"<td>{format_value(key, v)}</td>" for v in values
        )
        if two:
            cells += f'<td class="ratio">{_ratio(values[0], values[1])}</td>'
        rows.append(f"<tr><th>{html.escape(label)}</th>{cells}</tr>")

    source_label = {"live": "実測", "sample": "実測由来サンプル"}.get(
        result.get("source", ""), result.get("source", "")
    )
    conclusion_items = "".join(
        f"<li>{html.escape(line)}</li>" for line in result.get("conclusion", [])
    )
    conclusion_block = (
        f'<div class="conclusion"><h2>結論</h2><ul>{conclusion_items}</ul></div>'
        if conclusion_items else ""
    )

    return f"""<!DOCTYPE html>
<html lang="ja"><head><meta charset="utf-8">
<title>{html.escape(result.get('title', ''))} | uradori</title>
<style>{CSS}</style></head>
<body>
<div class="brand">uradori（裏取り）— AI実測キット</div>
<h1>{html.escape(result.get('title', ''))}</h1>
<div class="meta">
測定日: <b>{html.escape(str(result.get('measured_at', '')))}</b> ／ 種別: <b>{html.escape(source_label)}</b><br>
出典: {html.escape(result.get('source_note', ''))}<br>
タスク: {html.escape(result.get('task', ''))}
</div>
<table>
<thead><tr><th>指標</th>{head_cells}</tr></thead>
<tbody>
{chr(10).join(rows)}
</tbody>
</table>
{conclusion_block}
<div class="footer">uradori v{html.escape(str(result.get('version', '')))} — 数字は実測値のみ。未取得の項目は「未確認」と明記します。</div>
</body></html>"""


def write_report(result: dict, out_dir: Path, stem: str,
                 make_png: bool = True) -> dict:
    """HTML（正）と、可能ならPNGを書き出す。戻り値: {html: Path, png: Path|None}"""
    out_dir.mkdir(parents=True, exist_ok=True)
    html_path = out_dir / f"{stem}.html"
    html_path.write_text(render_html(result), encoding="utf-8")
    png_path = None
    if make_png:
        png_path = _to_png(html_path, out_dir / f"{stem}.png")
    return {"html": html_path, "png": png_path}


def _to_png(html_path: Path, png_path: Path) -> Path | None:
    if not PDF_PYTHON.exists():
        return None
    pdf_path = html_path.with_suffix(".pdf")
    try:
        subprocess.run(
            [str(PDF_PYTHON), "-m", "weasyprint",
             str(html_path), str(pdf_path)],
            check=True, capture_output=True, timeout=120,
        )
        subprocess.run(
            ["pdftoppm", "-png", "-r", "96", "-singlefile",
             str(pdf_path), str(png_path.with_suffix(""))],
            check=True, capture_output=True, timeout=120,
        )
    except (subprocess.SubprocessError, OSError):
        return None
    return png_path if png_path.exists() else None
