# GitLens Zero

GitLens Zero is a zero-dependency Python CLI that turns a Git repository's history into clear, evidence-based project insight. It uses the system `git` binary through `subprocess` and only the Python standard library at runtime, so it works offline and has no third-party packages to install.

It answers four different kinds of question, and keeps them deliberately separate:

1. **What happened?** Commits, authors, files, line churn, activity over time.
2. **What kind of change was it?** Pattern-based commit classification.
3. **Which part of the system may be involved?** Heuristic engineering-domain findings with evidence and confidence.
4. **How much should a reviewer care?** A qualitative, explainable potential-impact rating.

## Features

- Analyze a revision or range such as `HEAD`, `HEAD~10..HEAD`, `main..feature`, or `main...feature`
- Repository statistics: commits, contributors, files changed, insertions, deletions, net lines, merge count
- Contributor insights: commit/line shares, first/last activity, top areas and files, category mix
- File and directory hotspots with touch counts, churn, authors, rename history, and lifetimes
- Activity timelines grouped automatically by day, week, or month
- Project evolution phases derived from chronological commit slices
- Commit classification into Feature, Bug Fix, Refactor, Documentation, Test, Configuration, Security, Performance, Build Artifacts, Merge, Revert, and Other
- Heuristic domain detection for Authentication, Database, API, Frontend, Tests, Documentation, and more, each with evidence and confidence
- A documented Low/Medium/High potential-impact rating with explicit reasons
- Branch/revision comparison from the common merge base, including per-side analytics and file impact
- Fully self-contained HTML dashboards: dark/light theme, print support, charts, filters, sorting, commit drill-down
- Machine-readable JSON with a versioned schema
- Transparent generated/build artifact detection: always listed, optionally counted
- Fast batched Git diffs: two Git processes for regular commits instead of two per commit

## Requirements and installation

- Python 3.12 or newer
- Git available on `PATH`

Install as a command-line tool:

```bash
pip install -e .
gitlens version
```

Or run directly from a checkout with no installation:

```bash
python -m src.main version
python -m src.main analyze
```

Both entry points use the same implementation in `src/gitlens_zero/`.

## Usage

```bash
# Full reachable history from HEAD
gitlens analyze

# A bounded range
gitlens analyze HEAD~20..HEAD
gitlens analyze main..feature-auth --json

# Statistics only
gitlens stats HEAD~50..HEAD

# Limit a large history to its most recent 200 commits
gitlens analyze --limit 200

# Add project-specific generated-file patterns
gitlens analyze --exclude "*.generated.json" --exclude "vendor/**"

# Count generated/build files instead of excluding them (they remain listed)
gitlens analyze --include-generated

# Standalone HTML report
gitlens report HEAD --html reports/history.html
gitlens report HEAD --html reports/history.html --open

# Branch comparison
gitlens compare main feature-auth
gitlens compare main feature-auth --json
gitlens compare main feature-auth --html reports/compare.html --open
```

Run `gitlens --help` or `gitlens <command> --help` for every option.

### Command reference

| Command | Purpose |
| --- | --- |
| `gitlens analyze [RANGE]` | Human-readable analysis, or JSON with `--json` |
| `gitlens stats [RANGE]` | Compact fact-only statistics |
| `gitlens report [RANGE] --html PATH` | Self-contained HTML dashboard |
| `gitlens compare LEFT RIGHT` | Merge-base comparison of two revisions |
| `gitlens version` | Print the tool version |

Shared options: `--repo PATH`, `--exclude GLOB` (repeatable), `--include-generated`, `--json`. `analyze`, `stats`, and `report` also accept `--limit N`; `report` and `compare` accept `--html PATH` and `--open`.

When `RANGE` is omitted it defaults to `HEAD`, meaning the full history reachable from `HEAD`.

## Analytical model

Every output layer is labelled so a reader never confuses an observation with an inference:

| Layer | Meaning | Examples |
| --- | --- | --- |
| **Facts** | Directly observed from Git output | commit count, authors, files changed, additions/deletions, hotspot touches, activity dates |
| **Detected changes** | Pattern-based classification of message and diff shape | `categories`: Feature, Bug Fix, Documentation, Merge, … |
| **Heuristic interpretation** | A cautious inference about the system area involved, with evidence and confidence | `domain_findings`: Authentication, Database, API, … |
| **Potential impact** | A qualitative rating derived from explicit rules over the other layers | `risk`: level, confidence, reasons |

Classification is intentionally conservative. Conventional-commit prefixes take precedence (`docs: fix typo` is Documentation, not Bug Fix). A commit with insufficient evidence becomes `Other` instead of being overclaimed as a Feature. A commit touching only generated artifacts is `Build Artifacts`.

### Merge commits

Merge commits are counted as commits and appear in contributor totals, but their diffs are **not** re-counted in hotspots, domain findings, line totals, or risk. Those changes already belong to the commits on the merged branch. Commit-level detail for a merge shows its first-parent diff.

### Renames

A rename contributes one touch to its **destination** path. The source path is preserved as `old_path` in commit detail and as `renamed_from` on the hotspot, but it is not counted as a second live hotspot.

### Potential-impact formula

`risk.level` is evaluated top to bottom; the first matching rule wins:

- **High** — a high-risk domain (Authentication or Database) has a High-confidence, path-based finding, **and** a commit is large (more than 200 added + deleted lines) or broad (5 or more files).
- **Medium** — any high-risk domain was detected, **or** a single commit is large/broad, **or** three or more distinct domains were detected.
- **Low** — none of the above.

`risk.confidence` reflects how much of the evidence is structural (path-based) versus message-only. `risk.reasons` always lists the conditions that fired and the commits/domains involved. The wording stays cautious: "may affect", "potential impact", "review recommended".

## Generated and build artifacts

Common outputs such as `*.egg-info`, `build/`, `dist/`, `__pycache__`, `.pytest_cache`, `.mypy_cache`, `.tox`, `node_modules/`, `.venv`/`venv`, `*.pyc`, `*.egg`, `*.min.js`, and `*.map` are detected automatically. Detection is never silent:

- Every matched file and its pattern appears in `excluded_files` and in the report's artifact section.
- Matched files are excluded from substantive aggregates by default.
- `--include-generated` counts them as substantive while still listing them as matched artifacts.
- `--exclude PATTERN` adds patterns on top of the built-in defaults.

## HTML reports

`gitlens report` and `gitlens compare --html` produce a single self-contained `.html` file with:

- no external CSS, JavaScript, fonts, images, or network requests
- a responsive layout with dark/light theme toggle and print styling
- summary KPIs, risk panel, activity bar chart, category donut, contributor and hotspot tables
- searchable/sortable, filterable commit history with per-commit file drill-down
- copy-to-clipboard full commit hashes alongside shortened hashes
- explicit Fact / Detected / Heuristic / Impact labels on every section

The report can be opened directly from disk and shared without a server.

## JSON output

`--json` emits a stable, versioned document (`"schema_version": 1`). Top-level keys include:

`tool_version`, `generated_at`, `repository`, `repository_name`, `branch`, `head`, `revision_range`, `commit_count`, `merge_commit_count`, `include_generated`, `limit`, `total_files_changed`, `total_insertions`, `total_deletions`, `net_lines`, `contributors`, `contributor_stats`, `categories`, `hotspots`, `file_hotspots`, `changed_areas`, `directory_hotspots`, `domain_findings`, `risk`, `activity`, `evolution`, `summary`, `commits`, `excluded_files`.

`compare --json` returns a document with `left`, `right`, `left_tip`, `right_tip`, `merge_base`, `unrelated`, `left_only_count`, `right_only_count`, full per-side `left_analysis` / `right_analysis`, and `left_only_files` / `right_only_files` / `shared_files` deltas.

Commit-level `files_changed` / `insertions` / `deletions` are raw diff facts (including generated files and a merge's first-parent diff). Aggregate totals, hotspots, contributor line shares, and risk apply the generated-artifact and merge policy described above, so commit rows need not sum to the aggregate KPIs.

## Architecture

```text
Git repository
      |
Git CLI (batched diff-tree + git log)
      |
Structured parser (NUL/unit-separator delimited)
      |
+----------------------+-----------------------+
| Facts                | Detected changes      |
| metrics, hotspots,   | classifier            |
| activity, evolution  |                       |
+----------------------+-----------------------+
| Heuristic domains    | Potential impact      |
| impact.py            | impact.py             |
+----------------------+-----------------------+
      |
Summary + CLI + JSON + self-contained HTML
```

Project layout:

```text
src/
  __init__.py            # source-tree marker
  __main__.py            # python -m src
  main.py                # python -m src.main (zero-install entry point)
  gitlens_zero/
    __init__.py          # version
    main.py              # console-script entry point
    cli.py               # argparse, text/JSON output
    git_engine.py        # orchestration and Git queries
    utils.py             # Git execution, validation, errors
    parser.py            # log/diff-tree parsing
    models.py            # dataclasses and serialization
    metrics.py           # effective per-commit/total metrics
    excludes.py          # generated/build artifact patterns
    classifier.py        # detected commit categories
    impact.py            # heuristic domains and risk
    analytics.py         # contributors, hotspots, activity, evolution
    compare.py           # merge-base branch comparison
    summary.py           # fact-based narrative
    html_report.py       # self-contained dashboards
    analyzer.py          # legacy helper pipeline (not used by the CLI)
tests/                   # unittest suite and temporary-repo scenarios
```

## Zero-dependency explanation

No third-party runtime packages are used. The implementation relies on:

- `argparse` for the CLI
- `subprocess` for Git execution
- `pathlib` for paths
- `re` for message, path, and diff parsing
- `fnmatch` for artifact globs
- `collections` for counting and grouping
- `dataclasses` for typed models
- `html` for escaping
- `json` for machine-readable output
- `datetime`, `calendar`, `math` for timelines and charts
- `webbrowser` for the optional `--open` flag
- `unittest` for tests

See `STDLIB.md` for the dependency-to-stdlib mapping.

## Testing

```bash
python -m unittest discover -s tests
```

The suite creates disposable Git repositories and covers path/rename parsing, merge non-double-counting, generated-artifact inclusion, classifier precedence, domain confidence, risk branches, analytics aggregation, branch comparison, CLI error handling, and HTML escaping/self-containment.

## Screenshot

![GitLens Zero dashboard](git.png)

## Limitations

- Analysis is based on Git metadata and diff shape, not source-code semantics or file contents.
- Commit categories and domain findings are heuristics. They are labelled as such and should not be treated as authoritative.
- Binary files count as touches but contribute no line churn.
- Merge diffs are intentionally excluded from aggregates to avoid double-counting.
- Very large histories are processed in one pass with batched diffs; there is no persistent cache yet.
- The legacy `analyzer.py` module is kept for compatibility but is not used by the CLI pipeline.

## License

MIT
