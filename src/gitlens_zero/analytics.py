from __future__ import annotations

import calendar
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from typing import Iterable

from .metrics import commit_metrics, total_metrics
from .models import (
    ActivityPeriod,
    Commit,
    ContributorStats,
    DirectoryHotspot,
    EvolutionPhase,
    EvolutionSummary,
    FileChange,
    FileHotspot,
)


def parse_git_date(value: str) -> datetime | None:
    """Parse an ISO-8601 Git date into a timezone-aware UTC datetime."""
    if not value or value == "unknown":
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _commit_paths(commit: Commit, include_generated: bool = False) -> list[str]:
    """Return one destination path per substantive file change in a commit."""
    if commit.is_merge:
        return []
    paths: list[str] = []
    seen: set[str] = set()
    for change in commit.changes:
        if change.is_generated and not include_generated:
            continue
        path = change.path or change.old_path or ""
        if path and path not in seen:
            paths.append(path)
            seen.add(path)
    return paths


def _area_for_path(path: str) -> str:
    normalized = path.replace("\\", "/")
    parts = [part for part in normalized.split("/") if part]
    if len(parts) <= 1:
        return "(root)"
    return parts[0]


def _sorted_top(counter: Counter[str], limit: int = 5) -> dict[str, int]:
    ordered = sorted(counter.items(), key=lambda item: (-item[1], item[0]))
    return dict(ordered[:limit])


def build_contributor_stats(commits: Iterable[Commit], include_generated: bool = False) -> list[ContributorStats]:
    """Aggregate factual contribution totals per author (name + email)."""
    commit_list = list(commits)
    total_commits = len(commit_list)
    contributors: dict[tuple[str, str], ContributorStats] = {}
    first_dates: dict[tuple[str, str], datetime] = {}
    last_dates: dict[tuple[str, str], datetime] = {}
    area_counts: dict[tuple[str, str], Counter[str]] = {}
    file_counts: dict[tuple[str, str], Counter[str]] = {}
    category_counts: dict[tuple[str, str], Counter[str]] = {}

    for commit in commit_list:
        key = (commit.author or "Unknown", commit.author_email or "")
        stats = contributors.get(key)
        if stats is None:
            stats = ContributorStats(name=key[0], email=key[1])
            contributors[key] = stats
            area_counts[key] = Counter()
            file_counts[key] = Counter()
            category_counts[key] = Counter()

        stats.commits += 1
        if commit.is_merge:
            stats.merge_commits += 1
        files_changed, insertions, deletions = commit_metrics(commit, include_generated=include_generated)
        stats.files_changed += files_changed
        stats.insertions += insertions
        stats.deletions += deletions
        category_counts[key][commit.category] += 1

        paths = _commit_paths(commit, include_generated=include_generated)
        for path in paths:
            area_counts[key][_area_for_path(path)] += 1
            file_counts[key][path] += 1

        parsed_date = parse_git_date(commit.date)
        if parsed_date is not None:
            first_dates[key] = min(first_dates.get(key, parsed_date), parsed_date)
            last_dates[key] = max(last_dates.get(key, parsed_date), parsed_date)

    total_lines = sum(stats.insertions + stats.deletions for stats in contributors.values())
    result: list[ContributorStats] = []
    for key, stats in contributors.items():
        stats.categories = dict(sorted(category_counts[key].items(), key=lambda item: (-item[1], item[0])))
        stats.top_areas = _sorted_top(area_counts[key])
        stats.top_files = _sorted_top(file_counts[key])
        stats.commit_share = (stats.commits / total_commits * 100) if total_commits else 0.0
        stats.line_share = (
            ((stats.insertions + stats.deletions) / total_lines * 100) if total_lines else 0.0
        )
        if key in first_dates:
            stats.first_commit = first_dates[key].date().isoformat()
            stats.last_commit = last_dates[key].date().isoformat()
        result.append(stats)

    return sorted(result, key=lambda item: (-item.commits, -(item.insertions + item.deletions), item.name.lower()))


def build_file_hotspots(commits: Iterable[Commit], include_generated: bool = False) -> list[FileHotspot]:
    """Aggregate file touch counts, churn, authors, and lifetime per path."""
    hotspots: dict[str, FileHotspot] = {}
    first_dates: dict[str, datetime] = {}
    last_dates: dict[str, datetime] = {}

    for commit in commits:
        if commit.is_merge:
            continue
        parsed_date = parse_git_date(commit.date)
        seen: set[str] = set()
        for change in commit.changes:
            if change.is_generated and not include_generated:
                continue
            path = change.path or change.old_path or ""
            if not path or path in seen:
                continue
            seen.add(path)
            hotspot = hotspots.get(path)
            if hotspot is None:
                hotspot = FileHotspot(path=path)
                hotspots[path] = hotspot
            hotspot.touches += 1
            hotspot.insertions += max(0, change.additions)
            hotspot.deletions += max(0, change.deletions)
            hotspot.is_binary = hotspot.is_binary or change.is_binary
            if commit.author and commit.author not in hotspot.authors:
                hotspot.authors.append(commit.author)
            if change.old_path and change.old_path != path and change.old_path not in hotspot.renamed_from:
                hotspot.renamed_from.append(change.old_path)
            if parsed_date is not None:
                first_dates[path] = min(first_dates.get(path, parsed_date), parsed_date)
                last_dates[path] = max(last_dates.get(path, parsed_date), parsed_date)

    for path, hotspot in hotspots.items():
        hotspot.authors.sort()
        if path in first_dates:
            hotspot.first_commit = first_dates[path].date().isoformat()
            hotspot.last_commit = last_dates[path].date().isoformat()

    return sorted(
        hotspots.values(),
        key=lambda item: (-item.touches, -item.churn, item.path.lower()),
    )


def build_directory_hotspots(file_hotspots: Iterable[FileHotspot]) -> list[DirectoryHotspot]:
    """Aggregate file hotspots into directory-level hotspots."""
    directories: dict[str, DirectoryHotspot] = {}
    author_sets: dict[str, set[str]] = {}

    for hotspot in file_hotspots:
        normalized = hotspot.path.replace("\\", "/")
        parts = [part for part in normalized.split("/") if part]
        if len(parts) <= 1:
            paths = ["(root)"]
        else:
            paths = ["/".join(parts[:index]) for index in range(1, len(parts))]

        for path in paths:
            directory = directories.get(path)
            if directory is None:
                directory = DirectoryHotspot(path=path)
                directories[path] = directory
                author_sets[path] = set()
            directory.touches += hotspot.touches
            directory.files += 1
            directory.insertions += hotspot.insertions
            directory.deletions += hotspot.deletions
            author_sets[path].update(hotspot.authors)

    for path, directory in directories.items():
        directory.authors = sorted(author_sets[path])

    return sorted(
        directories.values(),
        key=lambda item: (-item.touches, -item.churn, item.path.lower()),
    )


def choose_granularity(commits: Iterable[Commit]) -> str:
    """Choose day/week/month buckets based on the observed date span."""
    dates = [parsed.date() for commit in commits if (parsed := parse_git_date(commit.date)) is not None]
    if not dates:
        return "day"
    span_days = (max(dates) - min(dates)).days + 1
    if span_days <= 31:
        return "day"
    if span_days <= 180:
        return "week"
    return "month"


def _bucket_key(value: date, granularity: str) -> tuple[str, date, date]:
    if granularity == "day":
        return (value.isoformat(), value, value)
    if granularity == "week":
        start = value - timedelta(days=value.weekday())
        end = start + timedelta(days=6)
        iso = value.isocalendar()
        return (f"{iso.year}-W{iso.week:02d}", start, end)
    if granularity == "month":
        start = value.replace(day=1)
        last_day = calendar.monthrange(value.year, value.month)[1]
        end = value.replace(day=last_day)
        return (f"{value.year:04d}-{value.month:02d}", start, end)
    raise ValueError(f"Unsupported activity granularity: {granularity}")


def build_activity(
    commits: Iterable[Commit],
    include_generated: bool = False,
    granularity: str = "auto",
) -> list[ActivityPeriod]:
    """Group commit and line activity into day, week, or month buckets."""
    commit_list = list(commits)
    if granularity == "auto":
        granularity = choose_granularity(commit_list)
    if granularity not in {"day", "week", "month"}:
        raise ValueError("granularity must be one of: auto, day, week, month")

    periods: dict[str, ActivityPeriod] = {}
    period_starts: dict[str, date] = {}
    period_ends: dict[str, date] = {}
    contributor_sets: dict[str, set[str]] = {}
    category_counts: dict[str, Counter[str]] = {}

    for commit in commit_list:
        parsed_date = parse_git_date(commit.date)
        if parsed_date is None:
            continue
        day = parsed_date.date()
        key, start, end = _bucket_key(day, granularity)
        period = periods.get(key)
        if period is None:
            period = ActivityPeriod(period=key)
            periods[key] = period
            period_starts[key] = start
            period_ends[key] = end
            contributor_sets[key] = set()
            category_counts[key] = Counter()

        period.commits += 1
        if commit.is_merge:
            period.merge_commits += 1
        files_changed, insertions, deletions = commit_metrics(commit, include_generated=include_generated)
        period.files_changed += files_changed
        period.insertions += insertions
        period.deletions += deletions
        if commit.author:
            contributor_sets[key].add(commit.author)
        category_counts[key][commit.category] += 1
        period_starts[key] = min(period_starts[key], day)
        period_ends[key] = max(period_ends[key], day)

    ordered = [periods[key] for key in sorted(periods)]
    cumulative_insertions = 0
    cumulative_deletions = 0
    for period in ordered:
        period.start = period_starts[period.period].isoformat()
        period.end = period_ends[period.period].isoformat()
        period.contributors = sorted(contributor_sets[period.period])
        period.categories = dict(
            sorted(category_counts[period.period].items(), key=lambda item: (-item[1], item[0]))
        )
        cumulative_insertions += period.insertions
        cumulative_deletions += period.deletions
        period.cumulative_insertions = cumulative_insertions
        period.cumulative_deletions = cumulative_deletions

    return ordered


def build_evolution(
    commits: Iterable[Commit],
    include_generated: bool = False,
) -> EvolutionSummary:
    """Summarize the project's date span and split history into up to four phases."""
    commit_list = sorted(
        (commit for commit in commits if parse_git_date(commit.date) is not None),
        key=lambda commit: parse_git_date(commit.date) or datetime.min.replace(tzinfo=timezone.utc),
    )
    if not commit_list:
        return EvolutionSummary()

    dates = [parse_git_date(commit.date).date() for commit in commit_list if parse_git_date(commit.date)]
    start = min(dates)
    end = max(dates)
    active_days = len(set(dates))
    total_files, total_insertions, total_deletions = total_metrics(
        commit_list, include_generated=include_generated
    )
    merge_count = sum(1 for commit in commit_list if commit.is_merge)

    # Group roughly three commits per phase, capped at four phases. Tiny
    # histories get one phase instead of one phase per commit.
    phase_count = max(1, min(4, (len(commit_list) + 2) // 3))
    chunk_size = (len(commit_list) + phase_count - 1) // phase_count
    phases: list[EvolutionPhase] = []
    for index in range(phase_count):
        chunk = commit_list[index * chunk_size : (index + 1) * chunk_size]
        if not chunk:
            continue
        chunk_dates = [parse_git_date(commit.date).date() for commit in chunk if parse_git_date(commit.date)]
        _, insertions, deletions = total_metrics(chunk, include_generated=include_generated)
        area_counts: Counter[str] = Counter()
        category_counts: Counter[str] = Counter()
        contributors: set[str] = set()
        files_changed = 0
        for commit in chunk:
            files, _, _ = commit_metrics(commit, include_generated=include_generated)
            files_changed += files
            if commit.author:
                contributors.add(commit.author)
            category_counts[commit.category] += 1
            for path in _commit_paths(commit, include_generated=include_generated):
                area_counts[_area_for_path(path)] += 1
        top_area = max(area_counts.items(), key=lambda item: (item[1], item[0]))[0] if area_counts else ""
        dominant_category = (
            max(category_counts.items(), key=lambda item: (item[1], item[0]))[0] if category_counts else ""
        )
        phases.append(
            EvolutionPhase(
                label=f"Phase {index + 1}",
                start=min(chunk_dates).isoformat() if chunk_dates else "",
                end=max(chunk_dates).isoformat() if chunk_dates else "",
                commits=len(chunk),
                insertions=insertions,
                deletions=deletions,
                files_changed=files_changed,
                contributors=sorted(contributors),
                top_area=top_area,
                dominant_category=dominant_category,
            )
        )

    return EvolutionSummary(
        start=start.isoformat(),
        end=end.isoformat(),
        span_days=(end - start).days + 1,
        active_days=active_days,
        commits=len(commit_list),
        merge_commits=merge_count,
        insertions=total_insertions,
        deletions=total_deletions,
        net_lines=total_insertions - total_deletions,
        phases=phases,
    )
