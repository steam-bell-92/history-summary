from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone

from . import __version__
from .analytics import (
    build_activity,
    build_contributor_stats,
    build_directory_hotspots,
    build_evolution,
    build_file_hotspots,
)
from .classifier import classify_commit
from .excludes import matched_exclude_pattern, resolve_detection_patterns
from .impact import assess_risk, detect_domain_findings, merge_domain_findings
from .metrics import total_metrics
from .models import AnalysisResult, Commit, DomainFinding, ExcludedFile
from .summary import generate_summary


def analyze_commits(
    commits: list[Commit],
    diff_lookup: dict[str, str] | None = None,
    exclude_patterns: list[str] | None = None,
    include_generated: bool = False,
) -> AnalysisResult:
    """Analyze pre-fetched commit objects (with optional raw diff text).

    This is a lower-level entry point than ``git_engine.build_analysis`` for
    callers that already have ``Commit`` objects and/or raw diff text on hand
    (for example, when replaying previously captured Git output) rather than
    a live repository to query. It applies the same merge, generated-artifact,
    classification, and aggregation policies as the main pipeline.
    """
    diff_lookup = diff_lookup or {}
    patterns = resolve_detection_patterns(list(exclude_patterns or []))

    contributors = sorted({commit.author for commit in commits if commit.author})
    categories: Counter[str] = Counter()
    hotspots: Counter[str] = Counter()
    changed_areas: Counter[str] = Counter()
    per_commit_domain_findings: list[DomainFinding] = []
    excluded: dict[str, str] = {}

    for commit in commits:
        diff_text = diff_lookup.get(commit.hash, commit.diff)

        for change in commit.changes:
            pattern = matched_exclude_pattern(change.path, patterns)
            if pattern is None and change.old_path:
                pattern = matched_exclude_pattern(change.old_path, patterns)
            change.is_generated = pattern is not None
            change.exclude_pattern = pattern
            if change.is_generated and pattern:
                excluded.setdefault(change.path, pattern)
                if change.old_path:
                    excluded.setdefault(change.old_path, pattern)

        category = classify_commit(
            commit.message,
            commit.changes,
            include_generated=include_generated,
            is_merge=commit.is_merge,
        )
        commit.category = category
        categories[category] += 1

        if commit.is_merge:
            continue

        if commit.changes:
            seen: set[str] = set()
            file_names = []
            for change in commit.changes:
                if change.is_generated and not include_generated:
                    continue
                path = change.path or change.old_path or ""
                if path and path not in seen:
                    seen.add(path)
                    file_names.append(path)
        else:
            file_names = extract_hotspots(diff_text, patterns)

        for file_name in file_names:
            hotspots[file_name] += 1
            changed_areas[_area_for_path(file_name)] += 1

        per_commit_domain_findings.extend(
            detect_domain_findings(commit.message, commit.changes, include_generated=include_generated)
        )

    domain_findings = merge_domain_findings(per_commit_domain_findings)
    risk = assess_risk(domain_findings, commits, include_generated=include_generated)
    total_files, total_insertions, total_deletions = total_metrics(
        commits, include_generated=include_generated
    )
    file_hotspots = build_file_hotspots(commits, include_generated=include_generated)

    result = AnalysisResult(
        commit_count=len(commits),
        merge_commit_count=sum(1 for commit in commits if commit.is_merge),
        include_generated=include_generated,
        contributors=contributors,
        contributor_stats=build_contributor_stats(commits, include_generated=include_generated),
        categories=dict(categories),
        hotspots=dict(hotspots),
        file_hotspots=file_hotspots,
        changed_areas=dict(changed_areas),
        directory_hotspots=build_directory_hotspots(file_hotspots),
        domain_findings=domain_findings,
        risk=risk,
        activity=build_activity(commits, include_generated=include_generated),
        evolution=build_evolution(commits, include_generated=include_generated),
        total_files_changed=total_files,
        total_insertions=total_insertions,
        total_deletions=total_deletions,
        generated_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        tool_version=__version__,
        summary="",
        commits=commits,
        excluded_files=[
            ExcludedFile(path=path, pattern=pattern, included_in_analysis=include_generated)
            for path, pattern in sorted(excluded.items())
        ],
    )
    result.summary = generate_summary(result)
    return result


def extract_hotspots(diff_text: str, patterns: tuple[str, ...] = ()) -> list[str]:
    """Extract file paths from a raw ``diff --git`` block.

    This is only a fallback for callers replaying captured diff text without
    structured ``FileChange`` records. Live analysis uses NUL-delimited
    ``diff-tree`` output instead.
    """
    paths: list[str] = []
    seen: set[str] = set()
    for line in diff_text.splitlines():
        if line.startswith("diff --git "):
            parts = line.split()
            if len(parts) >= 4:
                path = parts[3].removeprefix("b/")
                if path and path not in seen and matched_exclude_pattern(path, patterns) is None:
                    paths.append(path)
                    seen.add(path)
    return paths


def _area_for_path(path: str) -> str:
    normalized = path.replace("\\", "/")
    parts = [part for part in normalized.split("/") if part]
    if len(parts) <= 1:
        return "(root)"
    return parts[0]
