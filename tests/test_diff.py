"""レポート比較（report/diff.py）の単体テスト。"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from report.diff import build_diff  # noqa: E402
from report.render import render_html  # noqa: E402


def _result(measured_at, conditions, harness="claude-code-tokens"):
    return {
        "kit": "uradori",
        "version": "0.2.0",
        "harness": harness,
        "title": "テスト測定",
        "measured_at": measured_at,
        "source": "live",
        "source_note": "テスト",
        "task": "テストタスク",
        "conditions": [
            {"name": name, "metrics": {"total_input_tokens": total}}
            for name, total in conditions
        ],
        "conclusion": [],
    }


class TestBuildDiff(unittest.TestCase):
    def test_delta_and_percent(self):
        old = _result("2026-12-01T00:00:00+09:00", [("既定起動", 30000)])
        new = _result("2026-12-03T00:00:00+09:00", [("既定起動", 33000)])
        diff = build_diff(old, new)
        self.assertEqual(len(diff["conditions"]), 2)
        self.assertIn("前回 2026-12-01", diff["conditions"][0]["name"])
        self.assertIn("今回 2026-12-03", diff["conditions"][1]["name"])
        line = diff["conclusion"][0]
        self.assertIn("30,000 → 33,000", line)
        self.assertIn("+3,000", line)
        self.assertIn("+10.0%", line)

    def test_negative_delta(self):
        old = _result("2026-12-01T00:00:00+09:00", [("既定起動", 30000)])
        new = _result("2026-12-03T00:00:00+09:00", [("既定起動", 27000)])
        line = build_diff(old, new)["conclusion"][0]
        self.assertIn("-3,000", line)
        self.assertIn("-10.0%", line)

    def test_added_and_removed_conditions(self):
        old = _result("2026-12-01T00:00:00+09:00",
                      [("既定起動", 30000), ("旧条件", 1000)])
        new = _result("2026-12-03T00:00:00+09:00",
                      [("既定起動", 30000), ("新条件", 2000)])
        diff = build_diff(old, new)
        text = "\n".join(diff["conclusion"])
        self.assertIn("新条件: 今回から追加された条件", text)
        self.assertIn("旧条件: 今回は測定されなかった条件", text)
        names = [c["name"] for c in diff["conditions"]]
        self.assertEqual(len(names), 4)
        self.assertTrue(names[-1].startswith("旧条件"))

    def test_harness_mismatch_raises(self):
        old = _result("2026-12-01T00:00:00+09:00", [], harness="a")
        new = _result("2026-12-03T00:00:00+09:00", [], harness="b")
        with self.assertRaises(ValueError):
            build_diff(old, new)

    def test_diff_renders_as_report(self):
        old = _result("2026-12-01T00:00:00+09:00", [("既定起動", 30000)])
        new = _result("2026-12-03T00:00:00+09:00", [("既定起動", 33000)])
        out = render_html(build_diff(old, new))
        self.assertIn("前回との比較", out)
        self.assertIn("33,000", out)


if __name__ == "__main__":
    unittest.main()
