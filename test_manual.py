"""Acceptance tests for the offline CLI. No provider credentials or network needed."""
import contextlib
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import council


SCRIPT = Path(__file__).resolve().with_name("council.py")


class ManualTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)
        self.a = self.folder / "草稿 A.txt"
        self.b = self.folder / "草稿 B.txt"
        self.out = self.folder / "会审结果.md"
        self.task = "给定测量值能唯一确定楼龄吗？"
        self.text_a = "A：建议先标定磨损系数。\n100 × 100 = 10000"
        self.text_b = "B: 参数不可辨识。\n50 × 200 = 10000"
        self.a.write_text(self.text_a, encoding="utf-8-sig")
        self.b.write_text(self.text_b, encoding="utf-8")
        self.args = ["--manual", "--task", self.task,
                     "--draft-a", str(self.a), "--draft-b", str(self.b)]

    def cli(self, *args):
        env = dict(os.environ, OPENAI_API_KEY="", GEMINI_API_KEY="",
                   PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
        return subprocess.run(
            [sys.executable, "-B", str(SCRIPT), *args],
            cwd=self.folder, env=env, text=True, encoding="utf-8",
            capture_output=True, timeout=10,
        )

    def test_report_preserves_both_drafts_and_labels_manual_review(self):
        (self.folder / "unselected.txt").write_text("DO_NOT_INCLUDE", encoding="utf-8")
        result = self.cli(*self.args, "--output", str(self.out))
        self.assertEqual(result.returncode, 0, result.stderr)
        report = self.out.read_text(encoding="utf-8")
        for expected in (self.task, self.text_a, self.text_b):
            self.assertIn(expected, report)
        self.assertNotIn("DO_NOT_INCLUDE", report + result.stdout + result.stderr)
        self.assertNotIn("\ufeff", report)
        self.assertIn("未进行 AI 验证", report)
        self.assertIn("未调用任何模型", report)
        self.assertIn("分歧处理清单", report)
        self.assertIn("人工裁决记录", report)
        self.assertNotIn("【演示】", report)

    def test_manual_mode_never_calls_a_provider_even_with_credentials(self):
        output = io.StringIO()
        with patch.dict(os.environ, OPENAI_API_KEY="fake-A", GEMINI_API_KEY="fake-B"), \
             patch.object(sys, "argv", [str(SCRIPT), *self.args]), \
             patch.object(council, "Live") as client, \
             patch.object(council, "post") as post, \
             contextlib.redirect_stdout(output):
            self.assertEqual(council.main(), 0)
        client.assert_not_called()
        post.assert_not_called()
        for expected in (self.task, self.text_a, self.text_b):
            self.assertIn(expected, output.getvalue())
        for key in ("fake-A", "fake-B"):
            self.assertNotIn(key, output.getvalue())

    def test_refuses_to_overwrite_a_report_or_input(self):
        self.out.write_bytes(b"existing")
        for path in (self.out, self.a, self.b):
            with self.subTest(path=path.name):
                before = path.read_bytes()
                result = self.cli(*self.args, "--output", str(path))
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(path.read_bytes(), before)

    def test_modes_and_inputs_must_be_explicit(self):
        for args in (
            self.args + ["--live"],
            self.args + ["--evidence", str(self.a)],
            self.args[:-2],
            self.args[:3] + self.args[5:],
            self.args[:1] + self.args[3:],
            self.args[:2] + ["   "] + self.args[3:],
            self.args[:2] + ["T" * 3001] + self.args[3:],
            self.args[3:],
        ):
            with self.subTest(args=args):
                result = self.cli(*args, "--output", str(self.out))
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertNotIn("Traceback", result.stderr)
                self.assertFalse(self.out.exists())

    def test_invalid_inputs_are_not_truncated_or_submitted(self):
        for raw in (b"", b" \t\n", b"\xff\xfe", b"abc\x00xyz", b"x" * 1_000_001):
            with self.subTest(length=len(raw)):
                self.b.write_bytes(raw)
                result = self.cli(*self.args, "--output", str(self.out))
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertNotIn("Traceback", result.stderr)
                self.assertFalse(self.out.exists())

    def test_partial_flag_cannot_enable_live_mode(self):
        # Never send a request on a typo, even when credentials exist.
        with patch.dict(os.environ, OPENAI_API_KEY="fake-A", GEMINI_API_KEY="fake-B"), \
             patch.object(sys, "argv", [str(SCRIPT), "--liv", "--task", "test"]), \
             patch.object(council, "Live") as client, \
             patch.object(council, "post") as post, \
             contextlib.redirect_stderr(io.StringIO()), \
             contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit) as stop:
                council.main()
            self.assertEqual(stop.exception.code, 2)
        client.assert_not_called()
        post.assert_not_called()

    def test_reference_groups_and_distinct_line_counts(self):
        self.a.write_bytes("  共同句  \r\n共同句\r\nA: [E10] [E2] [E1]".encode())
        self.b.write_text("共同句\nB: [e1] [E3]", encoding="utf-8")
        result = self.cli(*self.args)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("共有 1 行，A 独有 1 行，B 独有 1 行", result.stdout)
        self.assertIn("共同引用编号：[E1]", result.stdout)
        self.assertIn("仅 A 引用：[E2]、[E10]", result.stdout)
        self.assertIn("仅 B 引用：[E3]", result.stdout)

    def test_nested_markdown_is_quoted_as_plain_text(self):
        mark = chr(96)
        draft = "内嵌代码\n" + mark * 5 + "\n## 这不是报告标题\n一个链接 [说明](./local)"
        self.a.write_text(draft, encoding="utf-8")
        result = self.cli(*self.args)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(mark * 6 + "text\n" + draft + "\n" + mark * 6, result.stdout)

    def test_both_independent_limits_apply(self):
        # One file hits the character ceiling, the other the byte ceiling.
        self.a.write_bytes(b"a" * 24000)
        self.b.write_bytes("雪".encode() * 20000)
        result = self.cli(*self.args)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("a" * 24000, result.stdout)
        self.assertIn("雪" * 20000, result.stdout)
        for oversized in (b"x" * 24001, "雪".encode() * 20000 + b"y"):
            self.a.write_bytes(oversized)
            result = self.cli(*self.args)
            self.assertEqual(result.returncode, 2, result.stderr)

    def test_suspicious_text_never_echoed(self):
        for text in ("sk-" + "X" * 30, "line\x1b[2Jend"):
            self.a.write_text(text, encoding="utf-8")
            result = self.cli(*self.args, "--output", str(self.out))
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertNotIn(text, result.stdout + result.stderr)
            self.assertFalse(self.out.exists())

    def test_missing_file_is_a_clean_usage_error(self):
        self.b.unlink()
        result = self.cli(*self.args)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertNotIn("Traceback", result.stderr)


if __name__ == "__main__":
    unittest.main()
