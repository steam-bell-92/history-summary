from __future__ import annotations

import re

from .models import FileChange


# Conventional-commit prefixes are the strongest available signal because the
# author explicitly declared the intent. They are evaluated before keyword
# heuristics so that, for example, ``docs: fix typo`` is Documentation rather
# than Bug Fix.
CONVENTIONAL_PREFIX = re.compile(r"^(?P<type>[a-zA-Z]+)(?:\([^)]*\))?!?:\s*")

CONVENTIONAL_CATEGORIES: dict[str, str] = {
    "feat": "Feature",
    "feature": "Feature",
    "fix": "Bug Fix",
    "bugfix": "Bug Fix",
    "hotfix": "Bug Fix",
    "docs": "Documentation",
    "doc": "Documentation",
    "test": "Test",
    "tests": "Test",
    "refactor": "Refactor",
    "perf": "Performance",
    "style": "Refactor",
    "chore": "Configuration",
    "build": "Configuration",
    "ci": "Configuration",
    "deps": "Configuration",
    "security": "Security",
    "sec": "Security",
    "revert": "Revert",
    "merge": "Merge",
}


def classify_commit(
    message: str,
    changes: list[FileChange] | str | None = None,
    include_generated: bool = False,
    is_merge: bool = False,
) -> str:
    """Assign a commit category using message text, changed paths, and diff shape.

    Classification is explicitly a *detected* layer, not a fact. The order of
    evidence is intentional:

    1. Merge commits are ``Merge``.
    2. A commit whose only changes are generated/build artifacts is
       ``Build Artifacts`` (unless generated files are included explicitly).
    3. A recognized conventional-commit prefix wins.
    4. Uniform path evidence (all documentation, all tests, all config) wins.
    5. Security/revert/refactor/fix/feature message and path heuristics.
    6. Rename-only changes are ``Refactor``.
    7. Anything without enough evidence is ``Other`` rather than being
       overclaimed as a Feature.
    """
    if is_merge:
        return "Merge"

    if isinstance(changes, str):
        changes = []
    changes = list(changes or [])

    substantive_changes = changes if include_generated else [change for change in changes if not change.is_generated]
    if changes and not substantive_changes:
        return "Build Artifacts"
    changes = substantive_changes

    normalized = message.lower().strip()
    if re.match(r"^merge\b", normalized):
        return "Merge"

    prefix_match = CONVENTIONAL_PREFIX.match(message)
    if prefix_match:
        prefix_category = CONVENTIONAL_CATEGORIES.get(prefix_match.group("type").lower())
        if prefix_category:
            return prefix_category

    if changes:
        if all(is_test_path(change.path) or is_test_path(change.old_path or "") for change in changes):
            return "Test"
        if all(is_doc_path(change.path) or is_doc_path(change.old_path or "") for change in changes):
            return "Documentation"
        if all(is_config_path(change.path) or is_config_path(change.old_path or "") for change in changes):
            return "Configuration"

    if re.search(r"\b(?:security|vuln|cve|oauth|jwt|permission|secure|exploit)\b", normalized):
        return "Security"
    if re.search(r"\b(?:revert|rollback)\b", normalized):
        return "Revert"

    if re.search(r"\b(?:fix|fixes|fixed|bug|issue|resolve|resolved|error|handle|crash)\b", normalized) or re.search(
        r"(?<!\.)\bpatch\b", normalized
    ):
        return "Bug Fix"
    if re.search(r"\b(?:refactor|cleanup|simplify|restructure|rename|optimize|tidy)\b", normalized):
        return "Refactor"
    if re.search(r"\b(?:docs|doc|readme|guide|documentation|markdown)\b", normalized):
        return "Documentation"
    if re.search(r"\b(?:test|tests|unit|spec|coverage|assert|fixture)\b", normalized):
        return "Test"
    if re.search(r"\b(?:config|settings|env|yaml|toml|requirements|docker|deploy|chore|ci|build)\b", normalized):
        return "Configuration"
    if re.search(r"\b(?:feat|feature|implement|introduce|support|add)\b", normalized):
        return "Feature"

    if changes and all(change.status.startswith(("R", "C")) for change in changes):
        return "Refactor"

    return "Other"


def is_test_path(path: str) -> bool:
    return path_contains_term(path, "test") or path_contains_term(path, "tests") or path_contains_term(path, "spec")


def is_doc_path(path: str) -> bool:
    return (
        path_contains_term(path, "docs")
        or path_contains_term(path, "doc")
        or path_contains_term(path, "readme")
        or path.endswith((".md", ".rst", ".adoc"))
    )


def is_config_path(path: str) -> bool:
    return any(
        path_contains_term(path, token)
        for token in [
            "pyproject",
            "requirements",
            "setup",
            "dockerfile",
            "package",
            "config",
            "settings",
            "env",
            "toml",
            "yaml",
            "yml",
        ]
    ) or path.endswith((".toml", ".yaml", ".yml", ".ini", ".cfg"))


def is_security_path(path: str) -> bool:
    return any(
        path_contains_term(path, token)
        for token in ["auth", "login", "session", "token", "oauth", "jwt", "permission", "security"]
    )


def is_api_path(path: str) -> bool:
    return any(
        path_contains_term(path, token)
        for token in ["api", "route", "routes", "endpoint", "handler", "controller", "server"]
    )


def is_frontend_path(path: str) -> bool:
    return any(
        path_contains_term(path, token)
        for token in ["frontend", "ui", "component", "view", "template", "page", "tsx", "jsx", "html", "css"]
    )


def path_contains_term(path: str, term: str) -> bool:
    tokens = path_tokens(path)
    return term.lower() in tokens


def path_tokens(path: str) -> set[str]:
    """Split a path into lowercase tokens, preserving camelCase boundaries.

    The camelCase split must happen *before* lowercasing; otherwise
    ``AuthService`` becomes the single token ``authservice`` and authentication
    detection silently stops working.
    """
    with_boundaries = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", path.replace("\\", "/"))
    parts = re.split(r"[^a-zA-Z0-9]+", with_boundaries)
    return {part.lower() for part in parts if part}
