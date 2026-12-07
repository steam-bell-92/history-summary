from __future__ import annotations

from .metrics import total_metrics
from .models import AnalysisResult


def generate_summary(result: AnalysisResult) -> str:
    """Build a concise, fact-based summary of the analyzed range.

    Every sentence here is derived directly from computed statistics
    (commit/file/line counts, classification counts, hotspot and area
    counts). No claims about intent, purpose, or subject matter are
    invented -- domain interpretation and potential impact are reported
    separately (see ``impact.py``) precisely so this summary can stick to
    what was actually observed.
    """
    if result.commit_count == 0:
        return "No commit history is available for the selected range."

    total_file_touches, total_additions, total_deletions = total_metrics(
        result.commits, include_generated=result.include_generated
    )
    contributor_text = ", ".join(result.contributors) if result.contributors else "no recorded contributors"
    merge_count = sum(1 for commit in result.commits if commit.is_merge)
    merge_text = f" ({merge_count} merge commit(s))" if merge_count else ""

    sentences = [
        f"{result.commit_count} commit(s){merge_text} from {contributor_text} touched {total_file_touches} file(s) "
        f"(+{total_additions}/-{total_deletions} lines)."
    ]

    if result.evolution.start and result.evolution.end:
        sentences.append(
            f"The analyzed history spans {result.evolution.start} to {result.evolution.end} "
            f"({result.evolution.active_days} active day(s))."
        )

    if result.contributor_stats:
        top_contributor = result.contributor_stats[0]
        sentences.append(
            f"The most active contributor was {top_contributor.name} "
            f"({top_contributor.commits} of {result.commit_count} commits)."
        )

    if result.categories:
        dominant_category, dominant_count = max(result.categories.items(), key=lambda item: (item[1], item[0]))
        sentences.append(
            f"The dominant commit category was {dominant_category} ({dominant_count} of {result.commit_count} commits)."
        )

    top_files = sorted(result.hotspots.items(), key=lambda item: (-item[1], item[0]))[:3]
    if top_files:
        files_text = ", ".join(f"{path} ({count}x)" for path, count in top_files)
        sentences.append(f"Most frequently touched file(s): {files_text}.")

    top_areas = sorted(result.changed_areas.items(), key=lambda item: (-item[1], item[0]))[:3]
    if top_areas:
        areas_text = ", ".join(f"{area} ({count})" for area, count in top_areas)
        sentences.append(f"Most changed area(s): {areas_text}.")

    if result.excluded_files:
        if result.include_generated:
            sentences.append(
                f"{len(result.excluded_files)} generated/build artifact file(s) matched detection patterns "
                "but were included because generated files were explicitly enabled."
            )
        else:
            sentences.append(
                f"{len(result.excluded_files)} generated/build artifact file(s) were excluded from this analysis "
                "(see the exclusion report for the full list and matched patterns)."
            )

    return " ".join(sentences)
