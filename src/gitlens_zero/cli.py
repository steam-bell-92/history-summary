from __future__ import annotations

import argparse
import json
import sys
import webbrowser
from pathlib import Path

from . import __version__
from .compare import compare_branches
from .git_engine import build_analysis
from .html_report import generate_comparison_html, generate_html_report
from .metrics import total_metrics
from .utils import GitCommandError, normalize_repo_path


RANGE_HELP = (
    "Revision or range to analyze, such as HEAD, HEAD~10..HEAD, or main..feature-auth. "
    "Defaults to HEAD (the full history reachable from HEAD)."
)


def build_parser() -> argparse.ArgumentParser:
    """Build the CLI argument parser for GitLens Zero."""
    parser = argparse.ArgumentParser(
        prog="gitlens",
        description="Zero-dependency Git history explainer for commits and project evolution.",
        epilog=(
            "Examples:\n"
            "  gitlens analyze\n"
            "  gitlens analyze HEAD~10..HEAD\n"
            "  gitlens analyze main..feature-auth --json\n"
            "  gitlens stats HEAD~5..HEAD\n"
            "  gitlens report HEAD --html reports/history.html --open\n"
            "  gitlens compare main feature-auth\n"
            "  gitlens compare main feature-auth --html reports/compare.html"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--version", action="version", version=f"gitlens-zero {__version__}")
    subparsers = parser.add_subparsers(dest="command")

    analyze_parser = subparsers.add_parser("analyze", help="Analyze a git revision range.")
    analyze_parser.add_argument("range", nargs="?", default="HEAD", help=RANGE_HELP)
    analyze_parser.add_argument("--repo", dest="repo", help="Repository path. Defaults to current directory.")
    analyze_parser.add_argument("--json", action="store_true", help="Emit machine-readable JSON output.")
    analyze_parser.add_argument("--limit", type=int, help="Analyze at most this many of the most recent commits.")
    _add_exclude_arguments(analyze_parser)

    stats_parser = subparsers.add_parser("stats", help="Show summary statistics for a revision range.")
    stats_parser.add_argument("range", nargs="?", default="HEAD", help=RANGE_HELP)
    stats_parser.add_argument("--repo", dest="repo", help="Repository path. Defaults to current directory.")
    stats_parser.add_argument("--json", action="store_true", help="Emit machine-readable JSON output.")
    stats_parser.add_argument("--limit", type=int, help="Analyze at most this many of the most recent commits.")
    _add_exclude_arguments(stats_parser)

    report_parser = subparsers.add_parser("report", help="Generate a standalone HTML report.")
    report_parser.add_argument("range", nargs="?", default="HEAD", help=RANGE_HELP)
    report_parser.add_argument("--repo", dest="repo", help="Repository path. Defaults to current directory.")
    report_parser.add_argument("--html", dest="html_path", help="Output file path for the HTML report.")
    report_parser.add_argument("--open", action="store_true", help="Open the generated report in a browser.")
    report_parser.add_argument("--limit", type=int, help="Analyze at most this many of the most recent commits.")
    _add_exclude_arguments(report_parser)

    compare_parser = subparsers.add_parser("compare", help="Compare two branches or revisions.")
    compare_parser.add_argument("left", help="Left branch, tag, or revision.")
    compare_parser.add_argument("right", help="Right branch, tag, or revision.")
    compare_parser.add_argument("--repo", dest="repo", help="Repository path. Defaults to current directory.")
    compare_parser.add_argument("--json", action="store_true", help="Emit machine-readable JSON output.")
    compare_parser.add_argument("--html", dest="html_path", help="Write a standalone HTML comparison report.")
    compare_parser.add_argument("--open", action="store_true", help="Open the HTML report in a browser.")
    _add_exclude_arguments(compare_parser)

    subparsers.add_parser("version", help="Print the program version.")

    return parser


def _add_exclude_arguments(subparser: argparse.ArgumentParser) -> None:
    """Add the shared, transparent generated/build artifact exclusion flags to a subcommand."""
    subparser.add_argument(
        "--exclude",
        dest="exclude_patterns",
        action="append",
        default=[],
        metavar="PATTERN",
        help=(
            "Additional glob pattern to treat as a generated/build artifact and exclude "
            "from analysis (repeatable). Applied on top of the built-in defaults "
            "(*.egg-info, build/, dist/, __pycache__, node_modules/, etc.)."
        ),
    )
    subparser.add_argument(
        "--include-generated",
        action="store_true",
        help=(
            "Do not exclude generated/build artifacts from analysis; treat every changed "
            "file as substantive. Excluded files are always listed transparently in output "
            "regardless of this flag -- this only controls whether they're counted."
        ),
    )


def run_cli(args: argparse.Namespace) -> int:
    """Dispatch the command to the relevant analysis workflow."""
    if not getattr(args, "command", None):
        return 2

    try:
        if args.command == "version":
            print(f"gitlens-zero {__version__}")
            return 0

        repo_path = normalize_repo_path(getattr(args, "repo", None))
        range_spec = getattr(args, "range", "HEAD") or "HEAD"
        exclude_patterns = getattr(args, "exclude_patterns", [])
        include_generated = getattr(args, "include_generated", False)
        limit = getattr(args, "limit", None)

        if args.command == "analyze":
            result = build_analysis(repo_path, range_spec, exclude_patterns, include_generated, limit=limit)
            if getattr(args, "json", False):
                print(json.dumps(result.as_dict(), indent=2, ensure_ascii=False))
            else:
                print(format_analysis_output(result))
            return 0

        if args.command == "stats":
            result = build_analysis(repo_path, range_spec, exclude_patterns, include_generated, limit=limit)
            if getattr(args, "json", False):
                print(json.dumps(result.as_dict(), indent=2, ensure_ascii=False))
            else:
                print(format_stats_output(result))
            return 0

        if args.command == "compare":
            comparison = compare_branches(
                repo_path,
                args.left,
                args.right,
                exclude_patterns=exclude_patterns,
                include_generated=include_generated,
            )
            html_path = getattr(args, "html_path", None)
            if getattr(args, "open", False) and not html_path:
                html_path = "reports/comparison.html"
            if html_path:
                output_path = _resolve_output_path(html_path)
                _write_report(output_path, generate_comparison_html(comparison))
                _maybe_open_report(args, output_path)
                return 0
            if getattr(args, "json", False):
                print(json.dumps(comparison.as_dict(), indent=2, ensure_ascii=False))
            else:
                print(format_comparison_output(comparison))
            return 0

        if args.command == "report":
            result = build_analysis(repo_path, range_spec, exclude_patterns, include_generated, limit=limit)
            output_path = _resolve_output_path(args.html_path or "reports/history.html")
            _write_report(output_path, generate_html_report(result))
            _maybe_open_report(args, output_path)
            return 0

        raise SystemExit(f"Unsupported command: {args.command}")
    except GitCommandError as error:
        detail = error.stderr or error.stdout or str(error)
        print(f"Error: {detail}", file=sys.stderr)
        print("Hint: use a valid revision such as HEAD, HEAD~10..HEAD, or main..feature.", file=sys.stderr)
        return 1
    except (RuntimeError, OSError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1


def _resolve_output_path(value: str) -> Path:
    output_path = Path(value)
    if not output_path.is_absolute():
        output_path = (Path.cwd() / output_path).resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    return output_path


def _write_report(output_path: Path, document: str) -> None:
    output_path.write_text(document, encoding="utf-8")
    print(f"Report saved to: {output_path}")


def _maybe_open_report(args: argparse.Namespace, output_path: Path) -> None:
    if not getattr(args, "open", False):
        return
    if webbrowser.open(output_path.as_uri()):
        print("Opened report in your browser.")
    else:
        print("Could not open a browser automatically.", file=sys.stderr)


def format_analysis_output(result) -> str:
    """Format a human-readable narrative analysis, keeping facts, detected changes,
    heuristic interpretation, and potential impact clearly separated."""
    merge_count = result.merge_commit_count or sum(1 for commit in result.commits if commit.is_merge)
    lines = [
        f"Repository: {result.repository}",
        f"Revision range: {result.revision_range}",
        f"Commit count: {result.commit_count}" + (f" ({merge_count} merge)" if merge_count else ""),
        f"Contributors: {', '.join(result.contributors) if result.contributors else 'None'}",
        f"Files changed: {result.total_files_changed}",
        f"Lines: +{result.total_insertions}/-{result.total_deletions} (net {result.net_lines:+d})",
        f"Categories (detected): {_format_counts(result.categories)}",
        f"Changed areas (facts): {_format_counts(result.changed_areas)}",
        f"File hotspots (facts): {_format_counts(result.hotspots)}",
        "",
        "What Changed:",
        f"  {result.summary}",
        "",
        "Why It Matters (heuristic interpretation -- may affect, review recommended):",
    ]
    if result.domain_findings:
        for finding in result.domain_findings:
            evidence = "; ".join(finding.evidence) if finding.evidence else "no evidence recorded"
            lines.append(f"  - {finding.domain} (confidence: {finding.confidence}) -- {evidence}")
    else:
        lines.append("  - No engineering domains were confidently detected from paths or commit messages.")
    lines.append("")
    lines.append(f"Potential impact: {result.risk.level} (confidence: {result.risk.confidence})")
    for reason in result.risk.reasons:
        lines.append(f"  - {reason}")

    if result.excluded_files:
        lines.append("")
        if result.include_generated:
            lines.append(
                f"Generated/build artifacts detected ({len(result.excluded_files)}) -- "
                "included in the statistics above:"
            )
        else:
            lines.append(
                f"Excluded generated/build artifacts ({len(result.excluded_files)}) -- "
                "not counted in the statistics above:"
            )
        for excluded in result.excluded_files[:10]:
            lines.append(f"  - {excluded.path} (matched pattern: {excluded.pattern})")
        if len(result.excluded_files) > 10:
            lines.append(f"  ... and {len(result.excluded_files) - 10} more")

    return "\n".join(lines)


def format_stats_output(result) -> str:
    """Format a compact, fact-only statistics summary."""
    total_files_changed, total_additions, total_deletions = total_metrics(
        result.commits, include_generated=result.include_generated
    )
    merge_count = sum(1 for commit in result.commits if commit.is_merge)
    lines = [
        f"Repository: {result.repository}",
        f"Revision range: {result.revision_range}",
        f"Total commits: {result.commit_count}" + (f" ({merge_count} merge)" if merge_count else ""),
        f"Files changed: {total_files_changed}",
        f"Additions: {total_additions}",
        f"Deletions: {total_deletions}",
        f"Net lines: {total_additions - total_deletions}",
        f"Contributors: {len(result.contributors)}",
        f"Top categories: {_format_counts(result.categories)}",
        f"Changed areas: {_format_counts(result.changed_areas)}",
    ]
    if result.excluded_files:
        if result.include_generated:
            lines.append(
                f"Generated/build artifacts matched: {len(result.excluded_files)} "
                "(included in the statistics above)"
            )
        else:
            lines.append(
                f"Excluded generated/build artifacts: {len(result.excluded_files)} (not counted above)"
            )
    return "\n".join(lines)


def format_comparison_output(comparison) -> str:
    """Format a concise, side-by-side branch comparison."""
    lines = [
        f"Branch comparison: {comparison.left} vs {comparison.right}",
        f"Left tip:  {comparison.left_tip[:12]}",
        f"Right tip: {comparison.right_tip[:12]}",
        f"Merge base: {comparison.merge_base[:12] if comparison.merge_base else 'none (unrelated histories)'}",
        f"Commits only in {comparison.left}: {comparison.left_only_count}",
        f"Commits only in {comparison.right}: {comparison.right_only_count}",
    ]
    if comparison.unrelated:
        lines.append("The histories are unrelated; full histories were analyzed and no merge-base file delta is available.")

    for label, analysis in (
        (comparison.left, comparison.left_analysis),
        (comparison.right, comparison.right_analysis),
    ):
        if analysis is None:
            continue
        lines.extend(
            [
                "",
                f"[{label}]",
                f"  Commits analyzed: {analysis.commit_count}",
                f"  Contributors: {len(analysis.contributors)}",
                f"  Files changed: {analysis.total_files_changed}",
                f"  Lines: +{analysis.total_insertions}/-{analysis.total_deletions} (net {analysis.net_lines})",
                f"  Categories: {_format_counts(analysis.categories)}",
                f"  Churn hotspots: {_format_counts({hotspot.path: hotspot.touches for hotspot in analysis.file_hotspots[:5]})}",
                f"  Potential impact: {analysis.risk.level} (confidence: {analysis.risk.confidence})",
            ]
        )

    if comparison.left_only_files:
        lines.extend(["", f"Files changed only on {comparison.left}:", *[f"  - {delta.path}" for delta in comparison.left_only_files[:10]]])
    if comparison.right_only_files:
        lines.extend(["", f"Files changed only on {comparison.right}:", *[f"  - {delta.path}" for delta in comparison.right_only_files[:10]]])
    if comparison.shared_files:
        lines.extend(["", "Files changed on both sides:", *[f"  - {delta.path}" for delta in comparison.shared_files[:10]]])

    return "\n".join(lines)


def _format_counts(counts: dict[str, int]) -> str:
    if not counts:
        return "None"
    ordered = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    return ", ".join(f"{name}: {count}" for name, count in ordered)
