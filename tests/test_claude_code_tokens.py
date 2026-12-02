"""ハーネスA（claude_code_tokens）の extract_metrics 単体テスト。

実測ペイロードの形は results/claude_code_tokens_20261201.json（2026-12-01 実測）
の usage 構造に合わせる。CLI 自体は実行しない（純関数のみ対象）。
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from harness.claude_code_tokens import extract_metrics


class TestExtractMetrics(unittest.TestCase):
    def test_full_payload_matches_measured_shape(self):
        # 2026-12-01 実測（既定起動）の usage をそのまま使う
        payload = {
            "usage": {
                "input_tokens": 2,
                "cache_creation_input_tokens": 21457,
                "cache_read_input_tokens": 9064,
                "output_tokens": 3,
            },
            "total_cost_usd": 0.1735368,
            "duration_ms": 23800,
        }
        m = extract_metrics(payload)
        self.assertEqual(m["input_tokens"], 2)
        self.assertEqual(m["cache_creation_input_tokens"], 21457)
        self.assertEqual(m["cache_read_input_tokens"], 9064)
        # 合計は3要素の和であること（レポートの結論はこの値で倍率を出す）
        self.assertEqual(m["total_input_tokens"], 30523)
        self.assertEqual(m["output_tokens"], 3)
        self.assertEqual(m["total_cost_usd"], 0.1735368)
        self.assertEqual(m["duration_sec"], 23.8)

    def test_missing_usage_yields_zeros_not_crash(self):
        m = extract_metrics({})
        self.assertEqual(m["total_input_tokens"], 0)
        self.assertEqual(m["output_tokens"], 0)
        self.assertIsNone(m["total_cost_usd"])
        self.assertIsNone(m["duration_sec"])

    def test_partial_cache_fields(self):
        payload = {"usage": {"input_tokens": 100, "output_tokens": 5}}
        m = extract_metrics(payload)
        self.assertEqual(m["cache_creation_input_tokens"], 0)
        self.assertEqual(m["cache_read_input_tokens"], 0)
        self.assertEqual(m["total_input_tokens"], 100)

    def test_null_duration_stays_none(self):
        payload = {"usage": {"input_tokens": 1}, "duration_ms": None}
        m = extract_metrics(payload)
        self.assertIsNone(m["duration_sec"])

    def test_duration_rounding(self):
        payload = {"usage": {}, "duration_ms": 20949}
        m = extract_metrics(payload)
        self.assertEqual(m["duration_sec"], 20.9)


if __name__ == "__main__":
    unittest.main()
