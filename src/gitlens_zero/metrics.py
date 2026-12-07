from __future__ import annotations

from typing import Iterable

from .models import Commit, FileChange


def substantive_changes(changes: Iterable[FileChange], include_generated: bool = False) -> list[FileChange]:
    """Return the changes that count as substantive for aggregate analysis.

    ``FileChange.is_generated`` is always a detection fact. Whether generated
    files are *included* in the analysis is a separate policy controlled by
    ``include_generated``.
    """
    if include_generated:
        return list(changes)
    return [change for change in changes if not change.is_generated]


def commit_metrics(
    commit: Commit,
    include_generated: bool = False,
    include_merges: bool = False,
) -> tuple[int, int, int]:
    """Return ``(files_changed, insertions, deletions)`` for aggregate analysis.

    Merge commits are excluded by default because their diff repeats changes
    already counted on the merged branch; their first-parent diff remains
    available for commit-level detail. For commits without parsed file changes
    (for example synthetic test commits) the raw commit fields are used.
    """
    if commit.is_merge and not include_merges:
        return (0, 0, 0)

    if not commit.changes:
        return (commit.files_changed, commit.insertions, commit.deletions)

    changes = substantive_changes(commit.changes, include_generated)
    files_changed = len(changes)
    insertions = sum(change.additions for change in changes if change.additions > 0)
    deletions = sum(change.deletions for change in changes if change.deletions > 0)
    return (files_changed, insertions, deletions)


def total_metrics(
    commits: Iterable[Commit],
    include_generated: bool = False,
    include_merges: bool = False,
) -> tuple[int, int, int]:
    """Aggregate effective file/line metrics across commits."""
    files_changed = 0
    insertions = 0
    deletions = 0
    for commit in commits:
        commit_files, commit_insertions, commit_deletions = commit_metrics(
            commit, include_generated=include_generated, include_merges=include_merges
        )
        files_changed += commit_files
        insertions += commit_insertions
        deletions += commit_deletions
    return (files_changed, insertions, deletions)
