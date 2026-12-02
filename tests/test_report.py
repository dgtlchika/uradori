"""レポート生成（JSON→HTML）とハーネスの単体テスト。"""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from harness import agy_compare  # noqa: E402
from report.render import format_value, render_html  # noqa: E402

SAMPLE_RESULT = {
    "kit": "uradori",
    "version": "0.1.0",
    "harness": "claude-code-tokens",
    "title": "テスト用タイトル",
    "measured_at": "2026-12-01T00:00:00+09:00",
    "source": "live",
    "source_note": "テスト出典",
    "task": "テストタスク",
    "conditions": [
        {"name": "条件A", "metrics": {"total_input_tokens": 30523,
                                      "total_cost_usd": 0.1735}},
        {"name": "条件B", "metrics": {"total_input_tokens": 12977,
                                      "total_cost_usd": 0.048}},
    ],
    "conclusion": ["結論テスト文。"],
}


class TestFormatValue(unittest.TestCase):
    def test_int_with_commas(self):
        self.assertEqual(format_value("total_input_tokens", 30523), "30,523")

    def test_cost_usd(self):
        self.assertEqual(format_value("total_cost_usd", 0.1735), "$0.1735")

    def test_none_is_dash(self):
        self.assertEqual(format_value("duration_sec", None), "—")


class TestRenderHtml(unittest.TestCase):
    def test_contains_title_and_conditions(self):
        out = render_html(SAMPLE_RESULT)
        self.assertIn("テスト用タイトル", out)
        self.assertIn("条件A", out)
        self.assertIn("条件B", out)

    def test_numbers_formatted_and_ratio(self):
        out = render_html(SAMPLE_RESULT)
        self.assertIn("30,523", out)
        self.assertIn("12,977", out)
        self.assertIn("2.35 倍", out)  # 30523 / 12977

    def test_conclusion_and_brand(self):
        out = render_html(SAMPLE_RESULT)
        self.assertIn("結論テスト文。", out)
        self.assertIn("uradori", out)


class TestAgySample(unittest.TestCase):
    def test_sample_loads_with_provenance(self):
        result = agy_compare.load_sample()
        self.assertEqual(result["source"], "sample")
        self.assertIn("2026-12-01", result["source_note"])
        totals = [c["metrics"]["total_input_tokens"]
                  for c in result["conditions"]]
        self.assertEqual(totals, [92834, 39568])

    def test_sample_renders(self):
        out = render_html(agy_compare.load_sample())
        self.assertIn("92,834", out)
        self.assertIn("実測由来サンプル", out)

    def test_build_result_schema(self):
        result = agy_compare.build_result(
            "2026-12-02", {"total_input_tokens": 100},
            {"total_input_tokens": 50}, ["x"], "note")
        self.assertEqual(result["kit"], "uradori")
        self.assertEqual(len(result["conditions"]), 2)


class TestMeasuredResultsOnDisk(unittest.TestCase):
    def test_live_result_json_is_valid(self):
        path = ROOT / "results" / "claude_code_tokens_20261201.json"
        if not path.exists():
            self.skipTest("実測JSONがまだ無い")
        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(data["kit"], "uradori")
        self.assertEqual(data["source"], "live")
        self.assertEqual(len(data["conditions"]), 2)


if __name__ == "__main__":
    unittest.main()
