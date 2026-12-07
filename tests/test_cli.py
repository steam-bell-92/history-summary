import contextlib
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from src.gitlens_zero.cli import build_parser, run_cli
from src.gitlens_zero.main import main


class CliTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self._tmp.name)
        self.git("init", "-b", "main")
        self.git("config", "user.email", "test@example.com")
        self.git("config", "user.name", "Test User")
        (self.repo / "app.py").write_text("print(1)\n", encoding="utf-8")
        self.git("add", ".")
        self.git("commit", "-m", "feat: initial app")

    def tearDown(self):
        self._tmp.cleanup()

    def git(self, *args: str) -> str:
        return subprocess.run(
            ["git", *args], cwd=self.repo, check=True, capture_output=True, text=True
        ).stdout

    def invoke(self, argv):
        args = build_parser().parse_args(argv)
        stdout = io.StringIO()
        stderr = io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = run_cli(args)
        return code, stdout.getvalue(), stderr.getvalue()

    def test_analyze_defaults_to_full_head_history(self):
        code, stdout, stderr = self.invoke(["analyze", "--repo", str(self.repo), "--json"])
        self.assertEqual(code, 0, stderr)
        payload = json.loads(stdout)
        self.assertEqual(payload["commit_count"], 1)
        self.assertEqual(payload["revision_range"], "HEAD")
        self.assertEqual(payload["commits"][0]["category"], "Feature")

    def test_no_command_prints_help_and_returns_usage_exit_code(self):
        with mock.patch("sys.argv", ["gitlens"]):
            stdout = io.StringIO()
            stderr = io.StringIO()
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                code = main()
        self.assertEqual(code, 2)
        self.assertIn("usage: gitlens", stderr.getvalue())

    def test_version_uses_single_source(self):
        code, stdout, stderr = self.invoke(["version"])
        self.assertEqual(code, 0, stderr)
        self.assertIn("gitlens-zero", stdout)

    def test_invalid_repository_path_has_friendly_error(self):
        code, _, stderr = self.invoke(["analyze", "HEAD", "--repo", str(self.repo / "app.py")])
        self.assertEqual(code, 1)
        self.assertIn("not a directory", stderr)
        self.assertNotIn("WinError", stderr)

    def test_invalid_revision_has_hint(self):
        code, _, stderr = self.invoke(["analyze", "does-not-exist..HEAD", "--repo", str(self.repo)])
        self.assertEqual(code, 1)
        self.assertIn("unknown revision", stderr)
        self.assertIn("Hint:", stderr)

    def test_report_writes_html_without_prompting(self):
        output = Path(self._tmp.name) / "report.html"
        code, stdout, stderr = self.invoke(
            ["report", "HEAD", "--repo", str(self.repo), "--html", str(output)]
        )
        self.assertEqual(code, 0, stderr)
        self.assertTrue(output.exists())
        self.assertIn("Report saved to:", stdout)
        self.assertNotIn("Would you like", stdout)

    def test_compare_writes_html_and_json(self):
        output = Path(self._tmp.name) / "compare.html"
        code, stdout, stderr = self.invoke(
            ["compare", "main", "HEAD", "--repo", str(self.repo), "--html", str(output)]
        )
        self.assertEqual(code, 0, stderr)
        self.assertTrue(output.exists())
        self.assertIn("Report saved to:", stdout)

        code, stdout, stderr = self.invoke(
            ["compare", "main", "HEAD", "--repo", str(self.repo), "--json"]
        )
        self.assertEqual(code, 0, stderr)
        payload = json.loads(stdout)
        self.assertEqual(payload["left"], "main")
        self.assertIn("left_analysis", payload)


if __name__ == "__main__":
    unittest.main()
