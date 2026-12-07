from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class FileChange:
    """Represents a single file-level change captured from Git."""

    path: str
    old_path: str | None = None
    status: str = "M"
    additions: int = 0
    deletions: int = 0
    is_binary: bool = False
    is_generated: bool = False
    exclude_pattern: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "old_path": self.old_path,
            "status": self.status,
            "additions": self.additions,
            "deletions": self.deletions,
            "is_binary": self.is_binary,
            "is_generated": self.is_generated,
            "exclude_pattern": self.exclude_pattern,
        }


@dataclass(slots=True)
class CommitStats:
    """Aggregate commit-level stats derived from Git output."""

    files_changed: int = 0
    insertions: int = 0
    deletions: int = 0


@dataclass(slots=True)
class Commit:
    """Represents a single git commit extracted from repository history."""

    hash: str
    author: str
    date: str
    message: str
    author_email: str = ""
    parents: list[str] = field(default_factory=list)
    category: str = "Other"
    files_changed: int = 0
    insertions: int = 0
    deletions: int = 0
    diff: str = ""
    changes: list[FileChange] = field(default_factory=list)

    @property
    def is_merge(self) -> bool:
        """A commit with more than one parent is a merge commit."""
        return len(self.parents) > 1

    def as_dict(self) -> dict[str, Any]:
        return {
            "hash": self.hash,
            "author": self.author,
            "author_email": self.author_email,
            "date": self.date,
            "message": self.message,
            "parents": list(self.parents),
            "is_merge": self.is_merge,
            "category": self.category,
            "files_changed": self.files_changed,
            "insertions": self.insertions,
            "deletions": self.deletions,
            "changes": [change.as_dict() for change in self.changes],
        }


@dataclass(slots=True)
class DomainFinding:
    """A single engineering domain (e.g. Authentication, Database) potentially affected
    by the changes, together with the evidence and confidence behind the detection.

    This is a heuristic interpretation layered on top of the raw changed files/areas --
    it answers "what part of the system might this touch", not "what files changed".
    """

    domain: str
    evidence: list[str] = field(default_factory=list)
    confidence: str = "Medium"  # "High" (path-based evidence) or "Medium" (message-text only)

    def as_dict(self) -> dict[str, Any]:
        return {"domain": self.domain, "evidence": list(self.evidence), "confidence": self.confidence}


@dataclass(slots=True)
class RiskAssessment:
    """A qualitative potential-impact rating derived from an explicit, documented formula.

    This is deliberately not a numeric score: the level (Low/Medium/High) is
    always accompanied by the specific reasons and confidence behind it, so the
    rating is explainable rather than an opaque number.
    """

    level: str = "Low"  # "Low" | "Medium" | "High"
    reasons: list[str] = field(default_factory=list)
    confidence: str = "Low"  # "Low" | "Medium" | "High"

    def as_dict(self) -> dict[str, Any]:
        return {"level": self.level, "reasons": list(self.reasons), "confidence": self.confidence}


@dataclass(slots=True)
class ExcludedFile:
    """A file that was excluded from analysis because it looked like a generated/build artifact."""

    path: str
    pattern: str
    included_in_analysis: bool = False

    def as_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "pattern": self.pattern,
            "included_in_analysis": self.included_in_analysis,
        }


@dataclass(slots=True)
class ContributorStats:
    """Factual per-author contribution totals for the analyzed range."""

    name: str
    email: str = ""
    commits: int = 0
    merge_commits: int = 0
    insertions: int = 0
    deletions: int = 0
    files_changed: int = 0
    first_commit: str = ""
    last_commit: str = ""
    commit_share: float = 0.0
    line_share: float = 0.0
    categories: dict[str, int] = field(default_factory=dict)
    top_areas: dict[str, int] = field(default_factory=dict)
    top_files: dict[str, int] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "email": self.email,
            "commits": self.commits,
            "merge_commits": self.merge_commits,
            "insertions": self.insertions,
            "deletions": self.deletions,
            "files_changed": self.files_changed,
            "first_commit": self.first_commit,
            "last_commit": self.last_commit,
            "commit_share": round(self.commit_share, 2),
            "line_share": round(self.line_share, 2),
            "categories": self.categories,
            "top_areas": self.top_areas,
            "top_files": self.top_files,
        }


@dataclass(slots=True)
class FileHotspot:
    """Factual change frequency and churn for one destination path."""

    path: str
    touches: int = 0
    insertions: int = 0
    deletions: int = 0
    authors: list[str] = field(default_factory=list)
    first_commit: str = ""
    last_commit: str = ""
    is_binary: bool = False
    renamed_from: list[str] = field(default_factory=list)

    @property
    def churn(self) -> int:
        return self.insertions + self.deletions

    def as_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "touches": self.touches,
            "insertions": self.insertions,
            "deletions": self.deletions,
            "churn": self.churn,
            "authors": self.authors,
            "first_commit": self.first_commit,
            "last_commit": self.last_commit,
            "is_binary": self.is_binary,
            "renamed_from": self.renamed_from,
        }


@dataclass(slots=True)
class DirectoryHotspot:
    """Factual aggregate for files under a directory."""

    path: str
    touches: int = 0
    files: int = 0
    insertions: int = 0
    deletions: int = 0
    authors: list[str] = field(default_factory=list)

    @property
    def churn(self) -> int:
        return self.insertions + self.deletions

    def as_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "touches": self.touches,
            "files": self.files,
            "insertions": self.insertions,
            "deletions": self.deletions,
            "churn": self.churn,
            "authors": self.authors,
        }


@dataclass(slots=True)
class ActivityPeriod:
    """Commit/line activity in one day, week, or month bucket."""

    period: str
    start: str = ""
    end: str = ""
    commits: int = 0
    merge_commits: int = 0
    insertions: int = 0
    deletions: int = 0
    files_changed: int = 0
    contributors: list[str] = field(default_factory=list)
    categories: dict[str, int] = field(default_factory=dict)
    cumulative_insertions: int = 0
    cumulative_deletions: int = 0

    def as_dict(self) -> dict[str, Any]:
        return {
            "period": self.period,
            "start": self.start,
            "end": self.end,
            "commits": self.commits,
            "merge_commits": self.merge_commits,
            "insertions": self.insertions,
            "deletions": self.deletions,
            "files_changed": self.files_changed,
            "contributors": self.contributors,
            "categories": self.categories,
            "cumulative_insertions": self.cumulative_insertions,
            "cumulative_deletions": self.cumulative_deletions,
        }


@dataclass(slots=True)
class EvolutionPhase:
    """A chronological phase of the project, derived from equal commit slices."""

    label: str
    start: str = ""
    end: str = ""
    commits: int = 0
    insertions: int = 0
    deletions: int = 0
    files_changed: int = 0
    contributors: list[str] = field(default_factory=list)
    top_area: str = ""
    dominant_category: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "label": self.label,
            "start": self.start,
            "end": self.end,
            "commits": self.commits,
            "insertions": self.insertions,
            "deletions": self.deletions,
            "files_changed": self.files_changed,
            "contributors": self.contributors,
            "top_area": self.top_area,
            "dominant_category": self.dominant_category,
        }


@dataclass(slots=True)
class EvolutionSummary:
    """High-level facts about how the project changed over the analyzed range."""

    start: str = ""
    end: str = ""
    span_days: int = 0
    active_days: int = 0
    commits: int = 0
    merge_commits: int = 0
    insertions: int = 0
    deletions: int = 0
    net_lines: int = 0
    phases: list[EvolutionPhase] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "start": self.start,
            "end": self.end,
            "span_days": self.span_days,
            "active_days": self.active_days,
            "commits": self.commits,
            "merge_commits": self.merge_commits,
            "insertions": self.insertions,
            "deletions": self.deletions,
            "net_lines": self.net_lines,
            "phases": [phase.as_dict() for phase in self.phases],
        }


@dataclass(slots=True)
class AnalysisResult:
    """Summary statistics and findings computed from a set of commits.

    Fields are grouped by what kind of claim they make:
      - Facts: commit_count, contributors, hotspots, changed_areas, and the raw
        commit/file data on ``commits`` -- directly observed from Git output.
      - Detected changes: ``categories`` -- pattern-based commit classification.
      - Heuristic interpretation: ``domain_findings`` -- possible engineering
        domains affected, with evidence and confidence.
      - Potential impact: ``risk`` -- a qualitative, explainable risk rating.
    """

    commit_count: int
    revision_range: str = ""
    repository: str = ""
    include_generated: bool = False
    limit: int | None = None
    contributors: list[str] = field(default_factory=list)
    categories: dict[str, int] = field(default_factory=dict)
    hotspots: dict[str, int] = field(default_factory=dict)
    changed_areas: dict[str, int] = field(default_factory=dict)
    domain_findings: list[DomainFinding] = field(default_factory=list)
    risk: RiskAssessment = field(default_factory=RiskAssessment)
    summary: str = ""
    commits: list[Commit] = field(default_factory=list)
    excluded_files: list[ExcludedFile] = field(default_factory=list)
    repository_name: str = ""
    branch: str = ""
    head: str = ""
    generated_at: str = ""
    tool_version: str = ""
    merge_commit_count: int = 0
    total_files_changed: int = 0
    total_insertions: int = 0
    total_deletions: int = 0
    contributor_stats: list[ContributorStats] = field(default_factory=list)
    file_hotspots: list[FileHotspot] = field(default_factory=list)
    directory_hotspots: list[DirectoryHotspot] = field(default_factory=list)
    activity: list[ActivityPeriod] = field(default_factory=list)
    evolution: EvolutionSummary = field(default_factory=EvolutionSummary)

    @property
    def net_lines(self) -> int:
        return self.total_insertions - self.total_deletions

    def as_dict(self) -> dict[str, Any]:
        """Return a JSON-friendly dictionary representation."""
        return {
            "schema_version": 1,
            "tool_version": self.tool_version,
            "generated_at": self.generated_at,
            "commit_count": self.commit_count,
            "merge_commit_count": self.merge_commit_count,
            "revision_range": self.revision_range,
            "repository": self.repository,
            "repository_name": self.repository_name,
            "branch": self.branch,
            "head": self.head,
            "include_generated": self.include_generated,
            "limit": self.limit,
            "total_files_changed": self.total_files_changed,
            "total_insertions": self.total_insertions,
            "total_deletions": self.total_deletions,
            "net_lines": self.net_lines,
            "contributors": self.contributors,
            "contributor_stats": [contributor.as_dict() for contributor in self.contributor_stats],
            "categories": self.categories,
            "hotspots": self.hotspots,
            "file_hotspots": [hotspot.as_dict() for hotspot in self.file_hotspots],
            "changed_areas": self.changed_areas,
            "directory_hotspots": [hotspot.as_dict() for hotspot in self.directory_hotspots],
            "domain_findings": [finding.as_dict() for finding in self.domain_findings],
            "risk": self.risk.as_dict(),
            "activity": [period.as_dict() for period in self.activity],
            "evolution": self.evolution.as_dict(),
            "summary": self.summary,
            "commits": [commit.as_dict() for commit in self.commits],
            "excluded_files": [excluded.as_dict() for excluded in self.excluded_files],
        }


@dataclass(slots=True)
class FileDelta:
    """Net file change on one or both sides of a branch comparison."""

    path: str
    left_additions: int = 0
    left_deletions: int = 0
    right_additions: int = 0
    right_deletions: int = 0

    @property
    def left_churn(self) -> int:
        return self.left_additions + self.left_deletions

    @property
    def right_churn(self) -> int:
        return self.right_additions + self.right_deletions

    def as_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "left_additions": self.left_additions,
            "left_deletions": self.left_deletions,
            "right_additions": self.right_additions,
            "right_deletions": self.right_deletions,
            "left_churn": self.left_churn,
            "right_churn": self.right_churn,
        }


@dataclass(slots=True)
class BranchComparison:
    """A factual comparison of two revisions from their merge base."""

    left: str
    right: str
    left_tip: str = ""
    right_tip: str = ""
    merge_base: str | None = None
    unrelated: bool = False
    left_only_count: int = 0
    right_only_count: int = 0
    left_analysis: AnalysisResult | None = None
    right_analysis: AnalysisResult | None = None
    left_only_files: list[FileDelta] = field(default_factory=list)
    right_only_files: list[FileDelta] = field(default_factory=list)
    shared_files: list[FileDelta] = field(default_factory=list)
    generated_at: str = ""
    tool_version: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "schema_version": 1,
            "tool_version": self.tool_version,
            "generated_at": self.generated_at,
            "left": self.left,
            "right": self.right,
            "left_tip": self.left_tip,
            "right_tip": self.right_tip,
            "merge_base": self.merge_base,
            "unrelated": self.unrelated,
            "left_only_count": self.left_only_count,
            "right_only_count": self.right_only_count,
            "left_analysis": self.left_analysis.as_dict() if self.left_analysis else None,
            "right_analysis": self.right_analysis.as_dict() if self.right_analysis else None,
            "left_only_files": [delta.as_dict() for delta in self.left_only_files],
            "right_only_files": [delta.as_dict() for delta in self.right_only_files],
            "shared_files": [delta.as_dict() for delta in self.shared_files],
        }
