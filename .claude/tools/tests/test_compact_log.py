"""Check what evidence reaches the agent through the compact-log CLI."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


class CompactLogTests(unittest.TestCase):
    def setUp(self):
        self.bash = "C:/Program Files/Git/bin/bash.exe" if os.name == "nt" else shutil.which("bash")
        if not self.bash or not Path(self.bash).is_file():
            self.skipTest("Bash unavailable")
        self.script = Path(__file__).resolve().parents[1] / "compact-log.sh"
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.log = Path(directory.name) / "run.log"
        self.log.write_text(
            "ERROR unrelated run\n" + "idle\n" * 10
            + "12:01 request-42 timed out\n" * 15 + "idle\n" * 30 + "tail marker\n",
            encoding="utf-8",
        )

    def compact(self, *args):
        return subprocess.run(
            [self.bash, self.script.as_posix(), self.log.as_posix(), "5", *args],
            capture_output=True, text=True, timeout=20,
        encoding="utf-8")

    def test_brief_returns_only_bounded_selected_context(self):
        for option, value in [("--request", "request-42"), ("--time", "12:01")]:
            with self.subTest(option=option):
                result = self.compact("--brief", option, value)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("request-42 timed out", result.stdout)
                self.assertNotIn("unrelated run", result.stdout)
                self.assertNotIn("tail marker", result.stdout)
                heading = "Request context" if option == "--request" else "Time context"
                excerpt = result.stdout.split(f"### {heading}\n", 1)[1]
                self.assertLessEqual(len(excerpt.splitlines()), 5)

    def test_brief_without_selector_shows_general_match(self):
        result = self.compact("--brief")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("ERROR unrelated run", result.stdout)
        self.assertNotIn("tail marker", result.stdout)

    def test_missing_selector_match_does_not_fall_back_to_unrelated_output(self):
        result = self.compact("--brief", "--request", "absent")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("no fixed-text matches", result.stdout)
        self.assertNotIn("unrelated run", result.stdout)
        self.assertNotIn("tail marker", result.stdout)

    def test_brief_rejects_two_selectors(self):
        result = self.compact("--brief", "--request", "request-42", "--time", "12:01")
        self.assertEqual(result.returncode, 2)
        self.assertIn("at most one", result.stderr)

    def test_default_report_keeps_general_matches_selected_context_and_tail(self):
        result = self.compact("--request", "request-42")
        self.assertEqual(result.returncode, 0, result.stderr)
        for marker in ("ERROR unrelated run", "request-42 timed out", "tail marker"):
            self.assertIn(marker, result.stdout)
