from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Sequence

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
from .models import AnalysisResult, Commit, DomainFinding, ExcludedFile, FileChange
from .parser import (
    merge_file_changes,
    parse_batch_name_status_output,
    parse_batch_numstat_output,
    parse_git_log_output,
    parse_name_status_output,
    parse_numstat_output,
)
from .summary import generate_summary
from .utils import GitCommandError, is_empty_repository, normalize_repo_path, run_git_command, validate_repository


def get_commit_range(repo_path: str | Path, range_spec: str = "HEAD", limit: int | None = None) -> list[Commit]:
    """Retrieve commits for a repo range using git log.

    A bare revision such as ``HEAD`` means the full history reachable from
    that revision. Both ``A..B`` and ``A...B`` ranges are passed through to
    Git. An empty repository returns an empty list rather than an opaque Git
    failure; an invalid revision in a non-empty repository still raises.
    """
    repo = validate_repository(repo_path)
    git_format = "--pretty=format:%H%x1f%an%x1f%ae%x1f%aI%x1f%P%x1f%s%x1e"
    arguments = ["log", git_format]
    if limit is not None:
        if limit <= 0:
            raise ValueError("--limit must be a positive integer")
        # ``-n`` keeps the newest commits; reverse them afterwards so the
        # analyzer still receives a chronological list.
        arguments.extend(["-n", str(limit)])
    else:
        arguments.append("--reverse")
    arguments.append(range_spec or "HEAD")

    try:
        output = run_git_command(repo, arguments)
    except GitCommandError:
        if is_empty_repository(repo):
            return []
        raise

    commits = parse_git_log_output(output)
    if limit is not None:
        commits.reverse()
    return commits


def build_analysis(
    repo_path: str | Path,
    range_spec: str = "HEAD",
    exclude_patterns: Sequence[str] | None = None,
    include_generated: bool = False,
    limit: int | None = None,
) -> AnalysisResult:
    """Analyze a commit range and produce project insight data.

    ``exclude_patterns`` adds extra glob patterns on top of the built-in
    generated/build artifact patterns. Generated files are always *detected*
    and listed transparently via ``AnalysisResult.excluded_files``. Pass
    ``include_generated=True`` to count them as substantive instead of
    excluding them from aggregate analysis.

    Merge commits are included in the commit list and contributor counts, but
    their diffs are not re-counted in hotspots, domains, line totals, or risk:
    those changes already belong to the commits on the merged branch. The
    commit-level detail for a merge uses its first-parent diff.
    """
    repo = validate_repository(repo_path)
    commits = get_commit_range(repo, range_spec, limit=limit)
    revision_label = range_spec or "HEAD"
    if not commits:
        branch, head = get_repository_metadata(repo)
        return AnalysisResult(
            commit_count=0,
            revision_range=revision_label,
            repository=str(repo),
            repository_name=repo.name,
            branch=branch,
            head=head,
            generated_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            tool_version=__version__,
            include_generated=include_generated,
            limit=limit,
            risk=assess_risk([], [], include_generated=include_generated),
            summary="No commit history is available for the selected range.",
        )

    patterns = resolve_detection_patterns(list(exclude_patterns or []))

    contributors = sorted({commit.author for commit in commits if commit.author})
    categories: Counter[str] = Counter()
    hotspots: Counter[str] = Counter()
    changed_areas: Counter[str] = Counter()
    per_commit_domain_findings: list[DomainFinding] = []
    excluded: dict[str, str] = {}
    changes_by_hash = get_commit_changes_batch(repo, commits)

    for commit in commits:
        changes = changes_by_hash.get(commit.hash, [])
        annotate_generated_changes(changes, patterns)
        commit.changes = changes
        commit.files_changed = len(changes)
        commit.insertions = sum(change.additions for change in changes if change.additions > 0)
        commit.deletions = sum(change.deletions for change in changes if change.deletions > 0)
        commit.category = classify_commit(
            commit.message,
            changes,
            include_generated=include_generated,
            is_merge=commit.is_merge,
        )
        categories[commit.category] += 1

        for change in changes:
            if change.is_generated and change.exclude_pattern:
                excluded.setdefault(change.path, change.exclude_pattern)
                if change.old_path:
                    excluded.setdefault(change.old_path, change.exclude_pattern)

        # Merge churn belongs to the commits on the merged branches. It is
        # intentionally not added to hotspots, areas, or domain evidence.
        if not commit.is_merge:
            for file_name in extract_files_from_changes(changes, include_generated=include_generated):
                hotspots[file_name] += 1
                changed_areas[area_for_path(file_name)] += 1
            per_commit_domain_findings.extend(
                detect_domain_findings(commit.message, changes, include_generated=include_generated)
            )

    domain_findings = merge_domain_findings(per_commit_domain_findings)
    risk = assess_risk(domain_findings, commits, include_generated=include_generated)
    total_files_changed, total_insertions, total_deletions = total_metrics(
        commits, include_generated=include_generated
    )
    file_hotspots = build_file_hotspots(commits, include_generated=include_generated)
    directory_hotspots = build_directory_hotspots(file_hotspots)
    branch, head = get_repository_metadata(repo)

    analysis = AnalysisResult(
        commit_count=len(commits),
        merge_commit_count=sum(1 for commit in commits if commit.is_merge),
        revision_range=revision_label,
        repository=str(repo),
        repository_name=repo.name,
        branch=branch,
        head=head,
        generated_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        tool_version=__version__,
        include_generated=include_generated,
        limit=limit,
        total_files_changed=total_files_changed,
        total_insertions=total_insertions,
        total_deletions=total_deletions,
        contributors=contributors,
        contributor_stats=build_contributor_stats(commits, include_generated=include_generated),
        categories=dict(categories),
        hotspots=dict(hotspots),
        file_hotspots=file_hotspots,
        changed_areas=dict(changed_areas),
        directory_hotspots=directory_hotspots,
        domain_findings=domain_findings,
        risk=risk,
        activity=build_activity(commits, include_generated=include_generated),
        evolution=build_evolution(commits, include_generated=include_generated),
        summary="",
        commits=commits,
        excluded_files=[
            ExcludedFile(path=path, pattern=pattern, included_in_analysis=include_generated)
            for path, pattern in sorted(excluded.items())
        ],
    )
    analysis.summary = generate_summary(analysis)
    return analysis


def get_commit_changes(repo_path: str | Path, revision: str | Commit) -> list[FileChange]:
    """Return structured file changes for a single commit.

    For merge commits the diff is taken against the first parent, which avoids
    emitting and later double-counting each parent's branch changes. Paths are
    used exactly as Git emits them under ``-z``; no ``a/``/``b/`` prefix
    stripping is applied because ``-z`` output is not prefixed, and doing so
    corrupts real repository paths such as ``b/config.py``.
    """
    repo = normalize_repo_path(str(repo_path))
    if isinstance(revision, Commit):
        commit_hash = revision.hash
        parents = revision.parents
    else:
        commit_hash = revision
        parents = []

    if len(parents) > 1:
        revisions = [parents[0], commit_hash]
    else:
        revisions = [commit_hash]

    base_arguments = ["diff-tree", "--root", "--no-commit-id", "-r", "-M", "-C", "-z"]
    name_status = run_git_command(repo, [*base_arguments, "--name-status", *revisions])
    numstat = run_git_command(repo, [*base_arguments, "--numstat", *revisions])
    return merge_file_changes(parse_name_status_output(name_status), parse_numstat_output(numstat))


def get_commit_changes_batch(repo_path: str | Path, commits: Sequence[Commit]) -> dict[str, list[FileChange]]:
    """Fetch file changes for many commits with two Git processes.

    Non-merge commits are batched through ``git diff-tree --stdin``. Merge
    commits are fetched individually because they need a first-parent diff.
    This replaces the O(2N) process pattern with O(2 + 2M), where M is the
    (usually small) number of merge commits.
    """
    repo = normalize_repo_path(str(repo_path))
    result: dict[str, list[FileChange]] = {}
    regular = [commit for commit in commits if not commit.is_merge]
    merges = [commit for commit in commits if commit.is_merge]

    if regular:
        input_text = "\n".join(commit.hash for commit in regular) + "\n"
        base_arguments = ["diff-tree", "--stdin", "--root", "-r", "-M", "-C", "-z"]
        name_status = run_git_command(repo, [*base_arguments, "--name-status"], input_text=input_text)
        numstat = run_git_command(repo, [*base_arguments, "--numstat"], input_text=input_text)
        name_status_records = parse_batch_name_status_output(name_status)
        numstat_records = parse_batch_numstat_output(numstat)
        for commit in regular:
            result[commit.hash] = merge_file_changes(
                name_status_records.get(commit.hash, []),
                numstat_records.get(commit.hash, []),
            )

    for commit in merges:
        result[commit.hash] = get_commit_changes(repo, commit)

    return result


def get_repository_metadata(repo_path: str | Path) -> tuple[str, str]:
    """Return ``(branch, head_commit)``, tolerating an empty repository."""
    repo = normalize_repo_path(str(repo_path))
    branch = ""
    head = ""
    try:
        branch = run_git_command(repo, ["rev-parse", "--abbrev-ref", "HEAD"]).strip()
        if branch == "HEAD":
            branch = "(detached HEAD)"
    except GitCommandError:
        branch = ""
    try:
        head = run_git_command(repo, ["rev-parse", "HEAD"]).strip()
    except GitCommandError:
        head = ""
    return branch, head


def annotate_generated_changes(changes: list[FileChange], patterns: tuple[str, ...]) -> None:
    """Mark each change as generated/build-artifact-or-not using the given patterns.

    Both the new and old path are checked (a rename into or out of a generated
    location still counts), and the matched pattern is recorded so it can be
    surfaced transparently in reports.
    """
    for change in changes:
        pattern = matched_exclude_pattern(change.path, patterns)
        if pattern is None and change.old_path:
            pattern = matched_exclude_pattern(change.old_path, patterns)
        change.is_generated = pattern is not None
        change.exclude_pattern = pattern


def extract_files_from_changes(changes: list[FileChange], include_generated: bool = False) -> list[str]:
    """Return one destination path per changed file, skipping generated artifacts.

    A rename or copy contributes its destination path once; the old path is
    commit-level detail, not a second live hotspot. Deletions still contribute
    the deleted path, because that is the file whose history ended.
    """
    files: list[str] = []
    seen: set[str] = set()
    for change in changes:
        if change.is_generated and not include_generated:
            continue
        path = change.path or change.old_path or ""
        if path and path not in seen:
            files.append(path)
            seen.add(path)
    return files


def area_for_path(path: str) -> str:
    """Return the top-level directory (or '(root)') that a path belongs to.

    This is a purely structural grouping used for the factual "changed
    areas" view -- it makes no claim about what engineering domain the area
    corresponds to (see ``impact.detect_domain_findings`` for that).
    """
    normalized = path.replace("\\", "/")
    parts = [part for part in normalized.split("/") if part]
    if len(parts) <= 1:
        return "(root)"
    return parts[0]


def get_repo_status(repo_path: str | Path) -> str:
    """Return git status output for a repository."""
    repo = normalize_repo_path(str(repo_path))
    return run_git_command(repo, ["status", "--short", "--branch"])
