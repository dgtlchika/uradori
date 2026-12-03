#!/usr/bin/env python3
"""レポート比較: 2つの測定結果JSONを比べ、変化をレポート化する。

同じハーネスの過去と現在の測定を並べ、条件ごとの入力トークン合計の
増減を結論として出す。出力は通常の測定結果と同じ共通スキーマ
（conditions は「条件名（前回 日付）」「条件名（今回 日付）」の組）に
するので、既存のレポート生成（report.render）をそのまま使える。

数字は両ファイルに実在する実測値だけを使う。片方にしか無い条件は
「追加／消滅」として明記し、欠けた指標は比較対象から外す。
"""
from __future__ import annotations


def _date_of(result: dict) -> str:
    return str(result.get("measured_at", ""))[:10] or "日付不明"


def _total(cond: dict) -> int | None:
    value = cond.get("metrics", {}).get("total_input_tokens")
    return value if isinstance(value, (int, float)) else None


def build_diff(old: dict, new: dict) -> dict:
    """旧・新の測定結果dictから比較レポート用dictを作る。"""
    if old.get("harness") != new.get("harness"):
        raise ValueError(
            f"ハーネスが違う測定は比較できません: "
            f"{old.get('harness')} vs {new.get('harness')}"
        )
    old_date, new_date = _date_of(old), _date_of(new)
    old_by_name = {c["name"]: c for c in old.get("conditions", [])}
    new_by_name = {c["name"]: c for c in new.get("conditions", [])}

    conditions: list[dict] = []
    conclusion: list[str] = []
    # 条件の並びは新しい側の順序を正とし、旧側にしか無い条件を末尾に足す。
    names = [c["name"] for c in new.get("conditions", [])]
    names += [n for n in old_by_name if n not in new_by_name]
    for name in names:
        old_cond = old_by_name.get(name)
        new_cond = new_by_name.get(name)
        if old_cond is not None:
            conditions.append(
                {"name": f"{name}（前回 {old_date}）",
                 "metrics": old_cond.get("metrics", {})}
            )
        if new_cond is not None:
            conditions.append(
                {"name": f"{name}（今回 {new_date}）",
                 "metrics": new_cond.get("metrics", {})}
            )
        old_total = _total(old_cond) if old_cond else None
        new_total = _total(new_cond) if new_cond else None
        if old_total is not None and new_total is not None:
            delta = new_total - old_total
            sign = "+" if delta >= 0 else ""
            pct = f"（{sign}{delta / old_total * 100:.1f}%）" if old_total else ""
            conclusion.append(
                f"{name}: 入力トークン合計 {old_total:,} → {new_total:,}"
                f"（{sign}{delta:,}）{pct}。"
            )
        elif new_total is not None:
            conclusion.append(
                f"{name}: 今回から追加された条件（入力トークン合計 {new_total:,}）。"
            )
        elif old_total is not None:
            conclusion.append(
                f"{name}: 今回は測定されなかった条件（前回 {old_total:,}）。"
            )

    return {
        "kit": new.get("kit", "uradori"),
        "version": new.get("version", ""),
        "harness": new.get("harness", ""),
        "title": f"{new.get('title', '')} — 前回との比較",
        "measured_at": new.get("measured_at", ""),
        "source": new.get("source", ""),
        "source_note": (
            f"比較: 前回 {_date_of(old)} の測定と今回 {_date_of(new)} の測定"
            f"（いずれも同梱・保存済みの実測JSON同士）"
        ),
        "task": new.get("task", ""),
        "conditions": conditions,
        "conclusion": conclusion,
    }
