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


import json  # noqa: E402
from unittest import mock  # noqa: E402

from harness import claude_code_tokens as cct  # noqa: E402


class TestConditions(unittest.TestCase):
    def test_four_conditions_defined(self):
        names = [c["name"] for c in cct.CONDITIONS]
        self.assertEqual(len(names), 4)
        self.assertIn("既定起動", names)
        self.assertIn("CLAUDE.md あり（約1,000字）", names)
        self.assertTrue(any("MCP" in n for n in names))

    def test_claude_md_text_is_about_1000_chars(self):
        # 条件名の「約1,000字」が実文と大きくズレないこと
        self.assertTrue(900 <= len(cct.CLAUDE_MD_TEXT) <= 1100)

    def test_mcp_config_points_at_claude_mcp_serve(self):
        cfg = cct.build_mcp_config()
        server = cfg["mcpServers"]["claude-code"]
        self.assertEqual(server["args"], ["mcp", "serve"])
        self.assertTrue(server["command"].endswith("claude"))

    def test_prepare_condition_dir_writes_files_and_mcp_args(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            parent = Path(tmp)
            md_cond = next(c for c in cct.CONDITIONS if "files" in c)
            workdir, args = cct._prepare_condition_dir(md_cond, parent, 0)
            self.assertTrue((workdir / "CLAUDE.md").exists())
            self.assertEqual(args, [])
            mcp_cond = next(c for c in cct.CONDITIONS if c.get("mcp_config"))
            workdir2, args2 = cct._prepare_condition_dir(mcp_cond, parent, 1)
            self.assertTrue((workdir2 / "mcp.json").exists())
            self.assertIn("--strict-mcp-config", args2)
            self.assertIn("--mcp-config", args2)


class TestBuildConclusion(unittest.TestCase):
    def _conds(self, base, tools_off, extra=None):
        conds = [
            {"name": "既定起動", "metrics": {"total_input_tokens": base}},
            {"name": '--tools ""（ツールなし）',
             "metrics": {"total_input_tokens": tools_off}},
        ]
        for name, total in (extra or []):
            conds.append({"name": name, "metrics": {"total_input_tokens": total}})
        return conds

    def test_ratio_and_delta_lines(self):
        lines = cct.build_conclusion(self._conds(
            30000, 12000, [("CLAUDE.md あり（約1,000字）", 31500)]))
        self.assertTrue(any("2.50 倍" in line for line in lines))
        self.assertTrue(any("+1,500" in line for line in lines))

    def test_negative_delta_line(self):
        lines = cct.build_conclusion(self._conds(
            30000, 12000, [("CLAUDE.md あり（約1,000字）", 29000)]))
        self.assertTrue(any("-1,000" in line for line in lines))

    def test_missing_base_yields_no_lines(self):
        conds = [{"name": "CLAUDE.md あり（約1,000字）",
                  "metrics": {"total_input_tokens": 100}}]
        self.assertEqual(cct.build_conclusion(conds), [])


class TestRunClaudeErrorHandling(unittest.TestCase):
    def _fake_proc(self, payload, returncode=0):
        proc = mock.Mock()
        proc.returncode = returncode
        proc.stdout = json.dumps(payload)
        proc.stderr = ""
        return proc

    def test_is_error_payload_raises(self):
        # 認証切れは終了コード0でも is_error で返る（2026-12-03 実測）。
        # ゼロの数字を「実測」として記録しないための回帰テスト。
        payload = {"is_error": True, "result": "Failed to authenticate",
                   "usage": {"input_tokens": 0}}
        with mock.patch.object(cct.subprocess, "run",
                               return_value=self._fake_proc(payload)):
            with self.assertRaises(RuntimeError):
                cct.run_claude([], ".")

    def test_nonzero_exit_raises(self):
        with mock.patch.object(cct.subprocess, "run",
                               return_value=self._fake_proc({}, returncode=1)):
            with self.assertRaises(RuntimeError):
                cct.run_claude([], ".")

    def test_ok_payload_passes_through(self):
        payload = {"is_error": False, "usage": {"input_tokens": 5}}
        with mock.patch.object(cct.subprocess, "run",
                               return_value=self._fake_proc(payload)):
            self.assertEqual(cct.run_claude([], "."), payload)
