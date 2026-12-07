from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path
from typing import Sequence


class GitCommandError(RuntimeError):
    """Raised when a Git command fails.

    The exception keeps the failing command and Git's own diagnostic text so
    the CLI can show an actionable message instead of a raw traceback.
    """

    def __init__(self, command: Sequence[str], returncode: int, stderr: str, stdout: str = "") -> None:
        self.command = list(command)
        self.returncode = returncode
        self.stderr = stderr.strip()
        self.stdout = stdout.strip()
        detail = self.stderr or self.stdout or "git command failed"
        super().__init__(f"Git command failed (exit {returncode}): {' '.join(self.command)} :: {detail}")


def run_git_command(
    repo_path: str | Path,
    args: Sequence[str],
    timeout: int = 120,
    input_text: str | None = None,
) -> str:
    """Execute a Git command in a repository and return stdout as text.

    Git is always invoked without a pager and with interactive prompts
    disabled. Output is decoded as UTF-8 (Git's path output is UTF-8 on all
    supported platforms) with replacement for malformed bytes so a single
    unusual filename cannot abort an analysis.
    """
    repository = Path(repo_path)
    command = ["git", "--no-pager", "-c", "core.quotepath=false", *list(args)]
    environment = os.environ.copy()
    environment.setdefault("GIT_OPTIONAL_LOCKS", "0")
    environment.setdefault("GIT_PAGER", "cat")
    environment.setdefault("GIT_TERMINAL_PROMPT", "0")

    try:
        result = subprocess.run(
            command,
            cwd=str(repository),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
            timeout=timeout,
            env=environment,
            input=input_text,
        )
    except FileNotFoundError as error:
        raise RuntimeError(
            "Git executable not found. Install Git and make sure it is available on your PATH."
        ) from error
    except NotADirectoryError as error:
        raise ValueError(f"Repository path is not a directory: {repository}") from error
    except PermissionError as error:
        raise ValueError(f"Permission denied while reading repository: {repository}") from error
    except subprocess.TimeoutExpired as error:
        raise RuntimeError(
            f"Git command timed out after {timeout}s: {' '.join(command)}"
        ) from error
    except OSError as error:
        raise ValueError(f"Could not run Git in {repository}: {error}") from error

    if result.returncode != 0:
        raise GitCommandError(command, result.returncode, result.stderr, result.stdout)
    return result.stdout


def normalize_repo_path(path: str | None) -> Path:
    """Resolve a repository path from user input or the current directory."""
    if path:
        candidate = Path(path).expanduser().resolve()
        if not candidate.exists():
            raise ValueError(f"Repository path does not exist: {candidate}")
        if not candidate.is_dir():
            raise ValueError(f"Repository path is not a directory: {candidate}")
        return candidate
    return Path.cwd().resolve()


def validate_repository(repo_path: str | Path) -> Path:
    """Confirm that ``repo_path`` is inside a Git repository and return its root.

    Git searches upward for a repository, which is usually convenient (a
    subdirectory of a checkout works). This check makes the failure mode
    explicit instead of silently returning an empty analysis for a path that
    is not under Git at all. The returned path is the repository's top-level
    directory when one is available, so metadata and report labels describe
    the repository rather than the subdirectory the user happened to be in.
    """
    repository = normalize_repo_path(str(repo_path))
    try:
        run_git_command(repository, ["rev-parse", "--git-dir"])
    except GitCommandError as error:
        detail = error.stderr.splitlines()[0] if error.stderr else "not a Git repository"
        raise ValueError(f"Not a Git repository: {repository} ({detail})") from error

    try:
        top_level = run_git_command(repository, ["rev-parse", "--show-toplevel"]).strip()
    except GitCommandError:
        # Bare repositories have no work tree; analyze them from the given path.
        return repository
    if not top_level:
        return repository
    return Path(top_level).resolve()


def is_empty_repository(repo_path: str | Path) -> bool:
    """Return True when the repository has no commits reachable from any ref."""
    repository = normalize_repo_path(str(repo_path))
    try:
        count = run_git_command(repository, ["rev-list", "--count", "--all"]).strip()
    except (RuntimeError, ValueError):
        return False
    return count == "0"


def sanitize_text(value: str) -> str:
    """Convert raw git output into plain text without control characters."""
    return re.sub(r"\s+", " ", value).strip()


def path_to_display(path: str) -> str:
    """Return a clean display path for the CLI and HTML report."""
    return path.replace("\\", "/")


def ensure_dir(path: str | os.PathLike[str]) -> Path:
    """Create a directory if it does not already exist."""
    target = Path(path)
    target.mkdir(parents=True, exist_ok=True)
    return target
