import subprocess
import tempfile
import unittest
from pathlib import Path

from src.gitlens_zero.git_engine import build_analysis, get_commit_changes, get_commit_changes_batch, get_commit_range
from src.gitlens_zero.impact import detect_domain_findings
from src.gitlens_zero.models import FileChange


class RegressionTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self._tmp.name)
        self.git("init", "-b", "main")
        self.git("config", "user.email", "test@example.com")
        self.git("config", "user.name", "Test User")

    def tearDown(self):
        self._tmp.cleanup()

    def git(self, *args: str) -> str:
        return subprocess.run(
            ["git", *args], cwd=self.repo, check=True, capture_output=True, text=True
        ).stdout

    def write(self, relative_path: str, content: str = "content\n") -> None:
        path = self.repo / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def commit_all(self, message: str) -> None:
        self.git("add", "-A")
        self.git("commit", "-m", message)

    def test_paths_beginning_with_a_or_b_are_not_corrupted(self):
        self.write("b/config.py", "value = 1\n")
        self.write("a/note.txt", "note\n")
        self.commit_all("initial")

        result = build_analysis(self.repo, "HEAD")

        self.assertIn("b/config.py", result.hotspots)
        self.assertIn("a/note.txt", result.hotspots)
        self.assertNotIn("config.py", result.hotspots)

    def test_rename_source_with_a_prefix_is_preserved_in_commit_detail(self):
        self.write("a/old.py", "value = 1\n")
        self.commit_all("initial")
        (self.repo / "a" / "old.py").rename(self.repo / "a" / "new.py")
        self.commit_all("refactor: rename file")

        result = build_analysis(self.repo, "HEAD~1..HEAD")
        change = result.commits[0].changes[0]

        self.assertEqual(change.old_path, "a/old.py")
        self.assertEqual(change.path, "a/new.py")
        self.assertIn("a/new.py", result.hotspots)
        self.assertNotIn("a/old.py", result.hotspots)

    def test_merge_commit_does_not_double_count_branch_changes(self):
        self.write("base.txt", "base\n")
        self.commit_all("initial")
        self.git("checkout", "-b", "feature")
        self.write("feature.txt", "feature\n")
        self.commit_all("feat: feature work")
        self.git("checkout", "main")
        self.write("main.txt", "main\n")
        self.commit_all("fix: main work")
        self.git("merge", "--no-ff", "feature", "-m", "Merge branch 'feature'")

        result = build_analysis(self.repo, "HEAD~2..HEAD")

        self.assertEqual(result.hotspots, {"feature.txt": 1, "main.txt": 1})
        self.assertEqual(result.categories.get("Merge"), 1)
        self.assertEqual(result.commits[-1].category, "Merge")
        self.assertTrue(result.commits[-1].is_merge)
        self.assertIn("1 merge commit(s)", result.summary)

    def test_include_generated_keeps_transparent_reporting_consistent(self):
        self.write("app.py", "print(1)\n")
        self.commit_all("initial")
        self.write("build/out.py", "print(2)\n")
        self.commit_all("build: regenerate output")

        excluded = build_analysis(self.repo, "HEAD~1..HEAD")
        included = build_analysis(self.repo, "HEAD~1..HEAD", include_generated=True)

        self.assertEqual(excluded.hotspots, {})
        self.assertEqual(len(excluded.excluded_files), 1)
        self.assertFalse(excluded.excluded_files[0].included_in_analysis)
        self.assertEqual(included.hotspots, {"build/out.py": 1})
        self.assertEqual(len(included.excluded_files), 1)
        self.assertTrue(included.excluded_files[0].included_in_analysis)
        self.assertEqual(included.commits[0].category, "Configuration")

    def test_subdirectory_analysis_uses_the_repository_root(self):
        self.write("src/app.py", "print(1)\n")
        self.commit_all("feat: add app")

        result = build_analysis(self.repo / "src", "HEAD")

        self.assertEqual(Path(result.repository), self.repo.resolve())
        self.assertEqual(result.repository_name, self.repo.name)
        self.assertIn("src/app.py", result.hotspots)

    def test_limit_keeps_the_most_recent_commits_in_chronological_order(self):
        for index in range(4):
            self.write(f"file{index}.txt", f"{index}\n")
            self.commit_all(f"change {index}")

        result = build_analysis(self.repo, "HEAD", limit=2)

        self.assertEqual([commit.message for commit in result.commits], ["change 2", "change 3"])
        self.assertEqual(result.limit, 2)

    def test_batched_diff_tree_matches_individual_commits_including_empty_commit(self):
        self.write("a.txt", "a\n")
        self.commit_all("first")
        self.git("commit", "--allow-empty", "-m", "empty")
        self.write("a.txt", "b\n")
        self.write("b.txt", "b\n")
        self.commit_all("second")

        commits = get_commit_range(self.repo, "HEAD")
        batch = get_commit_changes_batch(self.repo, commits)

        for commit in commits:
            expected = [
                (change.path, change.old_path, change.status, change.additions, change.deletions)
                for change in get_commit_changes(self.repo, commit)
            ]
            actual = [
                (change.path, change.old_path, change.status, change.additions, change.deletions)
                for change in batch[commit.hash]
            ]
            self.assertEqual(actual, expected)

    def test_camelcase_paths_are_tokenized_for_domain_detection(self):
        cases = {
            "src/AuthService.py": "Authentication",
            "src/UserAPI.py": "API",
            "src/DbSchema.py": "Database",
        }
        for path, expected_domain in cases.items():
            with self.subTest(path=path):
                findings = detect_domain_findings("change", [FileChange(path=path)])
                self.assertIn(expected_domain, {finding.domain for finding in findings})


if __name__ == "__main__":
    unittest.main()
