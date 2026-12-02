"""ハーネスB Mac側ランナーの指標計算テスト（agy実物は使わない）。"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from harness import agy_mac_runner  # noqa: E402


class TestExtractMetrics(unittest.TestCase):
    def test_uncached_is_total_minus_cache_read(self):
        payload = {
            "status": "SUCCESS",
            "duration_seconds": 43.62,
            "usage": {
                "input_tokens": 92834,
                "output_tokens": 5000,
                "cache_read_tokens": 53815,
            },
        }
        m = agy_mac_runner.extract_metrics(payload)
        self.assertEqual(m["total_input_tokens"], 92834)
        self.assertEqual(m["cache_read_input_tokens"], 53815)
        self.assertEqual(m["uncached_input_tokens"], 39019)
        self.assertEqual(m["uncached_ratio_pct"], 42.0)
        self.assertEqual(m["output_tokens"], 5000)
        self.assertEqual(m["duration_sec"], 43.6)

    def test_zero_cache_read(self):
        payload = {
            "status": "SUCCESS",
            "duration_seconds": 4.6,
            "usage": {"input_tokens": 12989, "output_tokens": 50,
                      "cache_read_tokens": 0},
        }
        m = agy_mac_runner.extract_metrics(payload)
        self.assertEqual(m["uncached_input_tokens"], 12989)
        self.assertEqual(m["uncached_ratio_pct"], 100.0)

    def test_missing_usage_is_zero_not_fabricated(self):
        m = agy_mac_runner.extract_metrics({"status": "SUCCESS"})
        self.assertEqual(m["total_input_tokens"], 0)
        self.assertIsNone(m["uncached_ratio_pct"])
        self.assertIsNone(m["duration_sec"])


class TestBuildConclusion(unittest.TestCase):
    def test_ratio_sentence(self):
        orch = {"total_input_tokens": 92834, "uncached_ratio_pct": 42.0}
        neon = {"total_input_tokens": 39568, "uncached_ratio_pct": 45.3}
        lines = agy_mac_runner.build_conclusion(orch, neon)
        self.assertEqual(len(lines), 2)
        self.assertIn("2.35 倍", lines[0])
        self.assertIn("42.0%", lines[1])
        self.assertIn("45.3%", lines[1])

    def test_empty_metrics_give_no_conclusion(self):
        self.assertEqual(agy_mac_runner.build_conclusion({}, {}), [])


if __name__ == "__main__":
    unittest.main()
