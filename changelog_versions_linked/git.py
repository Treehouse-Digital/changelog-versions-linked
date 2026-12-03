# Copyright 2026 Treehouse Digital
"""Git-related utilities for changelog versions linked."""

import re
import subprocess
from collections.abc import Callable
from pathlib import Path

__all__ = [
    "NoGitRemoteUrlError",
    "fetch_url",
    "get_tracked_changelog_files",
    "to_url_from_git",
]


class NoGitRemoteUrlError(RuntimeError):
    """Raised when no Git remote URL could be found."""


def _git(*args: str) -> str:
    """Run a git command and return its output as a string."""
    result = subprocess.run(
        ["git", *(str(arg) for arg in args)],
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip()


def get_tracked_changelog_files() -> list[Path]:
    """Call git ls-files to get any tracked CHANGELOG.md."""
    result = subprocess.run(
        ["git", "ls-files", "-z", "*CHANGELOG.md"],
        check=True,
        capture_output=True,
        text=True,
    )
    return [Path(filename) for filename in result.stdout.split("\0") if filename]


def fetch_url() -> str:
    """Fetch the Git remote URL for the current repository."""
    remote_url = None
    try:  # try current branch first
        current_branch = _git("rev-parse", "--abbrev-ref", "HEAD")
        default_remote = _git("config", "--get", f"branch.{current_branch}.remote")
        remote_url = _git("config", "--get", f"remote.{default_remote}.url")
    except subprocess.CalledProcessError:
        try:  # Then attempt to get default branch
            default_branch = _git("config", "--get", "init.defaultBranch")
            default_remote = _git("config", "--get", f"branch.{default_branch}.remote")
            remote_url = _git("config", "--get", f"remote.{default_remote}.url")
        except subprocess.CalledProcessError:
            try:  # Then just try origin as remote
                remote_url = _git("config", "--get", "remote.origin.url")
            except subprocess.CalledProcessError:
                # Just pull the first remote URL available
                try:
                    stdout = _git("config", "--get-regexp", r"remote\..+\.url")
                except subprocess.CalledProcessError:
                    remote_url = None
                else:
                    iter_urls = (line.split(" ", 1)[1] for line in stdout.splitlines())
                    remote_url = next(iter_urls, None)

    if remote_url is None:
        lines = [
            "No Git remote URL found from trying:",
            "1. Current branch remote",
            "2. Default branch remote",
            "3. Origin remote",
            "4. Any available remote URL",
        ]
        raise NoGitRemoteUrlError("\n".join(lines)) from None

    return remote_url


def to_url_from_git() -> Callable[[str], str]:
    """Generate a URL template function based on the current Git remote."""
    remote_url = fetch_url()

    if "github.com" in remote_url:
        prefix = remote_url.removesuffix(".git")
        prefix = re.sub(r".*?([^/:]+/[^/]+)$", r"\1", prefix)
        prefix = f"https://github.com/{prefix}/releases/tag/"

        def to_url(version: str) -> str:
            return f"{prefix}{version}"

    elif "gitlab.com" in remote_url:
        prefix = remote_url.removesuffix(".git")
        prefix = re.sub(r".*gitlab\.com[:/]", "", prefix)
        prefix = f"https://gitlab.com/{prefix}/-/releases/"

        def to_url(version: str) -> str:
            return f"{prefix}{version}"

    else:
        raise NotImplementedError

    return to_url
