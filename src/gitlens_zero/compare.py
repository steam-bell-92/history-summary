from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Sequence

from . import __version__
from .git_engine import build_analysis
from .models import BranchComparison, FileDelta
from .parser import parse_numstat_output
from .utils import GitCommandError, normalize_repo_path, run_git_command, validate_repository


def resolve_revision(repo_path: str | Path, revision: str) -> str:
    """Resolve a branch/tag/revision to a full commit hash."""
    repo = validate_repository(repo_path)
    try:
        return run_git_command(repo, ["rev-parse", "--verify", f"{revision}^{{commit}}"]).strip()
    except GitCommandError as error:
        detail = error.stderr.splitlines()[0] if error.stderr else f"unknown revision: {revision}"
        raise ValueError(f"Cannot resolve revision '{revision}': {detail}") from error


def _merge_base(repo: Path, left: str, right: str) -> str | None:
    try:
        output = run_git_command(repo, ["merge-base", left, right]).strip()
    except GitCommandError:
        return None
    return output or None


def _count(repo: Path, revision_range: str) -> int:
    try:
        return int(run_git_command(repo, ["rev-list", "--count", revision_range]).strip() or "0")
    except (RuntimeError, ValueError):
        return 0


def _file_changes(repo: Path, base: str, tip: str) -> dict[str, tuple[int, int]]:
    output = run_git_command(repo, ["diff", "--numstat", "-z", "--find-renames", base, tip])
    changes = parse_numstat_output(output)
    result: dict[str, tuple[int, int]] = {}
    for change in changes:
        path = change.path or change.old_path or ""
        if path:
            result[path] = (max(0, change.additions), max(0, change.deletions))
    return result


def _file_deltas(
    left_changes: dict[str, tuple[int, int]],
    right_changes: dict[str, tuple[int, int]],
) -> tuple[list[FileDelta], list[FileDelta], list[FileDelta]]:
    left_only: list[FileDelta] = []
    right_only: list[FileDelta] = []
    shared: list[FileDelta] = []

    for path, (additions, deletions) in left_changes.items():
        if path in right_changes:
            right_additions, right_deletions = right_changes[path]
            shared.append(
                FileDelta(
                    path=path,
                    left_additions=additions,
                    left_deletions=deletions,
                    right_additions=right_additions,
                    right_deletions=right_deletions,
                )
            )
        else:
            left_only.append(FileDelta(path=path, left_additions=additions, left_deletions=deletions))

    for path, (additions, deletions) in right_changes.items():
        if path not in left_changes:
            right_only.append(FileDelta(path=path, right_additions=additions, right_deletions=deletions))

    def sort_key(delta: FileDelta) -> tuple[int, str]:
        return (-(delta.left_churn + delta.right_churn), delta.path.lower())

    left_only.sort(key=sort_key)
    right_only.sort(key=sort_key)
    shared.sort(key=sort_key)
    return left_only, right_only, shared


def compare_branches(
    repo_path: str | Path,
    left: str,
    right: str,
    exclude_patterns: Sequence[str] | None = None,
    include_generated: bool = False,
) -> BranchComparison:
    """Compare two revisions from their merge base.

    The per-side analyses cover commits reachable from each tip but not from
    the merge base (``merge_base..tip``), which is the work unique to that
    side. If the histories are unrelated, full histories are analyzed and the
    comparison is marked ``unrelated`` with no file delta.
    """
    repo = validate_repository(repo_path)
    left_tip = resolve_revision(repo, left)
    right_tip = resolve_revision(repo, right)
    merge_base = _merge_base(repo, left_tip, right_tip)
    unrelated = merge_base is None

    if merge_base:
        left_range = f"{merge_base}..{left_tip}"
        right_range = f"{merge_base}..{right_tip}"
        left_only_count = _count(repo, left_range)
        right_only_count = _count(repo, right_range)
    else:
        left_range = left_tip
        right_range = right_tip
        left_only_count = _count(repo, left_tip)
        right_only_count = _count(repo, right_tip)

    left_analysis = build_analysis(
        repo,
        left_range,
        exclude_patterns=exclude_patterns,
        include_generated=include_generated,
    )
    right_analysis = build_analysis(
        repo,
        right_range,
        exclude_patterns=exclude_patterns,
        include_generated=include_generated,
    )

    if merge_base:
        left_changes = _file_changes(repo, merge_base, left_tip)
        right_changes = _file_changes(repo, merge_base, right_tip)
        left_only_files, right_only_files, shared_files = _file_deltas(left_changes, right_changes)
    else:
        left_only_files = []
        right_only_files = []
        shared_files = []

    return BranchComparison(
        left=left,
        right=right,
        left_tip=left_tip,
        right_tip=right_tip,
        merge_base=merge_base,
        unrelated=unrelated,
        left_only_count=left_only_count,
        right_only_count=right_only_count,
        left_analysis=left_analysis,
        right_analysis=right_analysis,
        left_only_files=left_only_files,
        right_only_files=right_only_files,
        shared_files=shared_files,
        generated_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        tool_version=__version__,
    )
