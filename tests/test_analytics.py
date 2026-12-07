import unittest

from src.gitlens_zero.analytics import (
    build_activity,
    build_contributor_stats,
    build_directory_hotspots,
    build_evolution,
    build_file_hotspots,
    choose_granularity,
    parse_git_date,
)
from src.gitlens_zero.analyzer import analyze_commits
from src.gitlens_zero.models import Commit, FileChange


def make_commit(
    hash_,
    author="Alice",
    email="alice@example.com",
    date="2026-01-01T12:00:00+00:00",
    message="change",
    category="Feature",
    changes=None,
    parents=None,
):
    return Commit(
        hash=hash_,
        author=author,
        author_email=email,
        date=date,
        message=message,
        category=category,
        parents=parents or ["parent"],
        changes=changes or [],
    )


class AnalyticsTests(unittest.TestCase):
    def test_parse_git_date_normalizes_to_utc(self):
        parsed = parse_git_date("2026-01-01T12:00:00+05:30")
        self.assertEqual(parsed.isoformat(), "2026-01-01T06:30:00+00:00")
        self.assertIsNone(parse_git_date("unknown"))

    def test_contributor_stats_include_lines_shares_and_dates(self):
        commits = [
            make_commit("a1", changes=[FileChange(path="src/a.py", additions=10, deletions=2)]),
            make_commit(
                "a2",
                date="2026-02-01T12:00:00+00:00",
                changes=[FileChange(path="src/b.py", additions=5, deletions=1)],
            ),
            make_commit(
                "b1",
                author="Bob",
                email="bob@example.com",
                date="2026-01-15T12:00:00+00:00",
                changes=[FileChange(path="docs/readme.md", additions=3, deletions=0)],
            ),
        ]

        stats = build_contributor_stats(commits)

        alice = next(item for item in stats if item.name == "Alice")
        bob = next(item for item in stats if item.name == "Bob")
        self.assertEqual(alice.commits, 2)
        self.assertEqual(alice.insertions, 15)
        self.assertEqual(alice.deletions, 3)
        self.assertEqual(alice.first_commit, "2026-01-01")
        self.assertEqual(alice.last_commit, "2026-02-01")
        self.assertAlmostEqual(alice.commit_share, 66.67, places=2)
        self.assertEqual(bob.commits, 1)
        self.assertAlmostEqual(bob.commit_share, 33.33, places=2)

    def test_merge_commit_counts_toward_commits_but_not_churn(self):
        merge = make_commit(
            "m1",
            parents=["p1", "p2"],
            changes=[FileChange(path="merged.py", additions=100, deletions=50)],
        )
        stats = build_contributor_stats([merge])[0]
        self.assertEqual(stats.commits, 1)
        self.assertEqual(stats.merge_commits, 1)
        self.assertEqual(stats.insertions, 0)
        self.assertEqual(stats.deletions, 0)

    def test_file_hotspots_use_destination_path_and_track_authors(self):
        commits = [
            make_commit(
                "a1",
                changes=[FileChange(path="src/new.py", old_path="src/old.py", additions=4, deletions=1, status="R100")],
            ),
            make_commit(
                "b1",
                author="Bob",
                date="2026-02-01T12:00:00+00:00",
                changes=[FileChange(path="src/new.py", additions=2, deletions=1)],
            ),
        ]

        hotspots = build_file_hotspots(commits)

        self.assertEqual(len(hotspots), 1)
        hotspot = hotspots[0]
        self.assertEqual(hotspot.path, "src/new.py")
        self.assertEqual(hotspot.touches, 2)
        self.assertEqual(hotspot.insertions, 6)
        self.assertEqual(hotspot.deletions, 2)
        self.assertEqual(hotspot.authors, ["Alice", "Bob"])
        self.assertEqual(hotspot.renamed_from, ["src/old.py"])
        self.assertEqual(hotspot.first_commit, "2026-01-01")
        self.assertEqual(hotspot.last_commit, "2026-02-01")

    def test_directory_hotspots_aggregate_nested_files(self):
        hotspots = build_file_hotspots(
            [
                make_commit(
                    "a1",
                    changes=[
                        FileChange(path="src/pkg/a.py", additions=5, deletions=1),
                        FileChange(path="src/b.py", additions=2, deletions=0),
                        FileChange(path="README.md", additions=1, deletions=0),
                    ],
                )
            ]
        )
        directories = {item.path: item for item in build_directory_hotspots(hotspots)}

        self.assertEqual(directories["src"].touches, 2)
        self.assertEqual(directories["src"].files, 2)
        self.assertEqual(directories["src/pkg"].touches, 1)
        self.assertEqual(directories["(root)"].touches, 1)

    def test_activity_buckets_and_cumulative_totals(self):
        commits = [
            make_commit(
                "a1",
                date="2026-01-01T12:00:00+00:00",
                changes=[FileChange(path="a.py", additions=3, deletions=1)],
            ),
            make_commit(
                "a2",
                date="2026-01-02T12:00:00+00:00",
                changes=[FileChange(path="a.py", additions=2, deletions=0)],
            ),
            make_commit(
                "a3",
                date="2026-02-10T12:00:00+00:00",
                changes=[FileChange(path="b.py", additions=4, deletions=0)],
            ),
        ]

        self.assertEqual(choose_granularity(commits), "week")
        activity = build_activity(commits, granularity="month")

        self.assertEqual([period.period for period in activity], ["2026-01", "2026-02"])
        self.assertEqual(activity[0].commits, 2)
        self.assertEqual(activity[0].insertions, 5)
        self.assertEqual(activity[0].cumulative_insertions, 5)
        self.assertEqual(activity[1].commits, 1)
        self.assertEqual(activity[1].cumulative_insertions, 9)

    def test_legacy_analyzer_applies_the_same_merge_and_artifact_policy(self):
        feature = make_commit(
            "f1",
            changes=[
                FileChange(path="src/app.py", additions=3, deletions=1),
                FileChange(path="build/out.js", additions=100, deletions=0, is_generated=True),
            ],
        )
        merge = make_commit(
            "m1",
            parents=["p1", "p2"],
            changes=[FileChange(path="src/app.py", additions=3, deletions=1)],
        )

        result = analyze_commits([feature, merge])

        self.assertEqual(result.hotspots, {"src/app.py": 1})
        self.assertEqual(result.categories.get("Merge"), 1)
        self.assertEqual(result.total_files_changed, 1)
        self.assertEqual(result.total_insertions, 3)
        self.assertEqual(len(result.excluded_files), 1)
        self.assertFalse(result.excluded_files[0].included_in_analysis)
        self.assertEqual(result.file_hotspots[0].path, "src/app.py")

    def test_evolution_summary_reports_span_and_phases(self):
        commits = [
            make_commit("a1", date="2026-01-01T12:00:00+00:00"),
            make_commit("a2", date="2026-01-05T12:00:00+00:00"),
            make_commit("a3", date="2026-01-10T12:00:00+00:00"),
            make_commit("a4", date="2026-01-20T12:00:00+00:00"),
        ]

        evolution = build_evolution(commits)

        self.assertEqual(evolution.start, "2026-01-01")
        self.assertEqual(evolution.end, "2026-01-20")
        self.assertEqual(evolution.span_days, 20)
        self.assertEqual(evolution.active_days, 4)
        self.assertEqual(evolution.commits, 4)
        self.assertGreaterEqual(len(evolution.phases), 1)
        self.assertEqual(sum(phase.commits for phase in evolution.phases), 4)


if __name__ == "__main__":
    unittest.main()
