import os
import unittest
from unittest.mock import patch
import subprocess
import sys
import tempfile
from pathlib import Path
import council

class CouncilTests(unittest.TestCase):
    def test_isolated_drafts_and_review(self):
        calls = []
        def mock(model, stage, packet):
            calls.append((model, stage, packet))
            return model + stage
        drafts, final = council.run("test", "[E1] test", mock)
        self.assertEqual(len(calls), 3)
        self.assertTrue(all("draft_data" not in c[2] for c in calls[:2]))
        self.assertEqual(calls[-1][2]["draft_data"], {"Hydrogen":"Hydrogendraft","Astra":"Astradraft"})
        self.assertEqual(final["text"], "Astrareview")

    def test_failure_does_not_review(self):
        def mock(model, stage, packet):
            self.assertEqual(stage, "draft")
            if model == "Hydrogen":
                raise RuntimeError("HTTP 429")
            return "one"
        drafts, final = council.run("test", "", mock)
        self.assertIn("429", drafts["Hydrogen"]["error"])
        self.assertIn("error", final)

    def test_provider_payloads_and_extractors(self):
        azure_shape = {"status":"completed","output":[{"type":"message","content":[{"type":"output_text","text":"Astra"}]}]}
        google_shape = {"candidates":[{"finishReason":"STOP","content":{"parts":[{"thought":True,"text":"omit"},{"text":"Gemini"}]}}]}
        client = council.Live({"GEMINI_API_KEY":"fake","OPENAI_API_KEY":"fake"}, 10, 5000)
        with patch("council.post", side_effect=[google_shape, azure_shape]) as post:
            self.assertEqual(client("Hydrogen", "draft", {}), "Gemini")
            self.assertEqual(client("Astra", "review", {}), "Astra")
            self.assertIn("gemini-4-hydrogen", post.call_args_list[0].args[0])
            request = post.call_args_list[1].args[2]
            self.assertEqual(request["model"], "gpt-6.3-astra")
            self.assertEqual(request["reasoning"]["effort"], "max")
            self.assertFalse(request["store"])

    def test_unfinished_responses_are_not_accepted(self):
        with self.assertRaises(RuntimeError):
            council.openai_text({"status":"incomplete"})
        with self.assertRaises(RuntimeError):
            council.gemini_text({"candidates":[{"finishReason":"MAX_TOKENS"}]})

    def test_cli_default_never_overwrites(self):
        with tempfile.TemporaryDirectory() as temp:
            p = Path(temp) / "report.md"
            cmd = [sys.executable, "council.py", "--output", str(p)]
            subprocess.run(cmd, check=True, capture_output=True)
            report = p.read_text(encoding="utf-8")
            self.assertIn("未调用真实模型", report)
            self.assertNotEqual(subprocess.run(cmd, capture_output=True).returncode, 0)
            self.assertEqual(p.read_text(encoding="utf-8"), report)

    def test_cli_refuses_live_without_keys(self):
        cmd = [sys.executable, "council.py", "--live", "--task", "test"]
        found = subprocess.run(cmd, capture_output=True,
                               env={**os.environ, "PYTHONIOENCODING": "utf-8",
                                    "OPENAI_API_KEY": "", "GEMINI_API_KEY": ""})
        self.assertEqual(found.returncode, 2)
        self.assertIn("未发送请求".encode(), found.stderr)

