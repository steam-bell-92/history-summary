import unittest

from src.gitlens_zero.html_report import generate_comparison_html, generate_html_report
from src.gitlens_zero.models import AnalysisResult, BranchComparison as BranchModel, Commit, ContributorStats, EvolutionSummary, FileChange, FileHotspot, RiskAssessment


def sample_result() -> AnalysisResult:
    commit = Commit(
        hash="a" * 40,
        author="Alice <script>alert(1)</script>",
        author_email="alice@example.com",
        date="2026-01-01T12:00:00+00:00",
        message="feat: add <b>unsafe</b> markup",
        parents=["p"],
        category="Feature",
        changes=[FileChange(path="src/app.py", additions=3, deletions=1, status="M")],
    )
    return AnalysisResult(
        commit_count=1,
        merge_commit_count=0,
        revision_range="HEAD~1..HEAD",
        repository="/repo",
        repository_name="demo-repo",
        branch="main",
        head="a" * 40,
        generated_at="2026-01-02T03:04:05+00:00",
        tool_version="0.1.0",
        contributors=["Alice"],
        contributor_stats=[ContributorStats(name="Alice", email="alice@example.com", commits=1, insertions=3, deletions=1)],
        categories={"Feature": 1},
        hotspots={"src/app.py": 1},
        file_hotspots=[FileHotspot(path="src/app.py", touches=1, insertions=3, deletions=1, authors=["Alice"])],
        changed_areas={"src": 1},
        evolution=EvolutionSummary(start="2026-01-01", end="2026-01-01", span_days=1, active_days=1, commits=1, insertions=3, deletions=1, net_lines=2),
        risk=RiskAssessment(level="Low", reasons=["No high-risk domain was detected."], confidence="Low"),
        summary="One <script>alert(1)</script> commit changed src/app.py.",
        commits=[commit],
    )


class HtmlReportTests(unittest.TestCase):
    def test_report_is_self_contained_and_escapes_content(self):
        document = generate_html_report(sample_result())

        self.assertTrue(document.startswith("<!DOCTYPE html>"))
        self.assertIn("<style>", document)
        self.assertIn("</script>", document)
        self.assertNotIn("<script src=", document)
        self.assertNotIn("<link rel=\"stylesheet\"", document)
        self.assertNotIn("http://", document)
        self.assertNotIn("https://", document)
        self.assertNotIn("<script>alert(1)</script>", document)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", document)
        self.assertIn("demo-repo", document)
        self.assertIn("File hotspots", document)
        self.assertIn("Potential impact", document)

    def test_report_includes_every_major_section(self):
        document = generate_html_report(sample_result())

        for anchor in (
            'id="overview"',
            'id="stats"',
            'id="activity"',
            'id="contributors"',
            'id="categories"',
            'id="domains"',
            'id="hotspots"',
            'id="directories"',
            'id="evolution"',
            'id="impact"',
            'id="commits"',
            'id="excluded"',
        ):
            self.assertIn(anchor, document)

    def test_empty_result_still_renders(self):
        document = generate_html_report(AnalysisResult(commit_count=0, summary="No commit history is available."))
        self.assertIn("No commit history is available.", document)
        self.assertIn("No substantive file changes", document)

    def test_comparison_report_renders_both_sides(self):
        left = sample_result()
        right = sample_result()
        right.repository_name = "other-repo"
        comparison = BranchModel(
            left="main",
            right="feature",
            left_tip="a" * 40,
            right_tip="b" * 40,
            merge_base="c" * 40,
            left_only_count=1,
            right_only_count=2,
            left_analysis=left,
            right_analysis=right,
            generated_at="2026-01-02T03:04:05+00:00",
            tool_version="0.1.0",
        )

        document = generate_comparison_html(comparison)

        self.assertIn("main", document)
        self.assertIn("feature", document)
        self.assertIn("Only on main", document)
        self.assertIn("Only on feature", document)
        self.assertIn("Changed on both sides", document)
        self.assertIn("self-contained offline report", document)


if __name__ == "__main__":
    unittest.main()
