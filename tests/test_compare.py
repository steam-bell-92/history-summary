import subprocess
import tempfile
import unittest
from pathlib import Path

from src.gitlens_zero.compare import compare_branches


class BranchComparisonTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self._tmp.name)
        self.git("init", "-b", "main")
        self.git("config", "user.email", "test@example.com")
        self.git("config", "user.name", "Test User")
        self.write("base.txt", "base\n")
        self.commit_all("initial")
        self.git("checkout", "-b", "feature")
        self.write("feature.txt", "feature\n")
        self.commit_all("feat: add feature")
        self.write("feature.txt", "feature changed\n")
        self.commit_all("fix: correct feature")
        self.git("checkout", "main")
        self.write("main.txt", "main\n")
        self.commit_all("docs: main notes")

    def tearDown(self):
        self._tmp.cleanup()

    def git(self, *args: str) -> str:
        return subprocess.run(
            ["git", *args], cwd=self.repo, check=True, capture_output=True, text=True
        ).stdout

    def write(self, relative_path: str, content: str) -> None:
        path = self.repo / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def commit_all(self, message: str) -> None:
        self.git("add", "-A")
        self.git("commit", "-m", message)

    def test_compare_branches_from_merge_base(self):
        comparison = compare_branches(self.repo, "main", "feature")

        self.assertIsNotNone(comparison.merge_base)
        self.assertEqual(comparison.left_only_count, 1)
        self.assertEqual(comparison.right_only_count, 2)
        self.assertEqual(comparison.left_analysis.commit_count, 1)
        self.assertEqual(comparison.right_analysis.commit_count, 2)
        self.assertEqual(comparison.left_analysis.categories, {"Documentation": 1})
        self.assertEqual(comparison.right_analysis.categories, {"Feature": 1, "Bug Fix": 1})
        self.assertEqual([delta.path for delta in comparison.left_only_files], ["main.txt"])
        self.assertEqual([delta.path for delta in comparison.right_only_files], ["feature.txt"])
        self.assertEqual(comparison.shared_files, [])

    def test_compare_identical_revisions_is_empty(self):
        comparison = compare_branches(self.repo, "main", "main")

        self.assertEqual(comparison.left_only_count, 0)
        self.assertEqual(comparison.right_only_count, 0)
        self.assertEqual(comparison.left_analysis.commit_count, 0)
        self.assertEqual(comparison.right_analysis.commit_count, 0)
        self.assertEqual(comparison.left_only_files, [])
        self.assertEqual(comparison.right_only_files, [])

    def test_compare_serializes_to_json_friendly_dict(self):
        payload = compare_branches(self.repo, "main", "feature").as_dict()
        self.assertEqual(payload["schema_version"], 1)
        self.assertEqual(payload["left"], "main")
        self.assertEqual(payload["right"], "feature")
        self.assertIn("left_analysis", payload)
        self.assertIn("right_analysis", payload)
        self.assertIn("left_only_files", payload)


if __name__ == "__main__":
    unittest.main()
