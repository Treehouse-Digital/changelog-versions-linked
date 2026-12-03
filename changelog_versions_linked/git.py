# Copyright 2026 Treehouse Digital
"""Git-related utilities for changelog versions linked."""

from __future__ import annotations

import contextlib
import re
import subprocess
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable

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


class _AttemptsOnDecorate(list):
    def __init__(self) -> None:
        super().__init__()
        self._remote_url = None

    @property
    def remote_url(self) -> str | None:
        """Return the currently determined remote URL, if any."""
        return self._remote_url

    def __call__(self, msg: str) -> None:
        def call_func_on_decorate(func: Callable[[], None]) -> None:
            if self.remote_url is None:
                self.append(msg)
                with contextlib.suppress(subprocess.CalledProcessError):
                    value = func()
                if isinstance(value, str) and (value := value.strip()):
                    self._remote_url = value

        return call_func_on_decorate

    def raise_if_no_remote_url(self) -> None:
        """Raise an error if no remote URL could be determined."""
        if self.remote_url is None:
            lines = [
                "No Git remote URL found from trying:",
                *(f"{count}. {line}" for count, line in enumerate(self, start=1)),
            ]
            raise NoGitRemoteUrlError("\n".join(lines)) from None


def fetch_url() -> str:
    """Fetch the Git remote URL for the current repository."""
    attempt_on_decorate = _AttemptsOnDecorate()

    @attempt_on_decorate("Current branch remote")
    def try_current_branch() -> str:
        current_branch = _git("rev-parse", "--abbrev-ref", "HEAD")
        current_remote = _git("config", "--get", f"branch.{current_branch}.remote")
        return _git("config", "--get", f"remote.{current_remote}.url")

    @attempt_on_decorate("Default branch remote")
    def try_default_branch() -> str:
        default_branch = _git("config", "--get", "init.defaultBranch")
        default_remote = _git("config", "--get", f"branch.{default_branch}.remote")
        return _git("config", "--get", f"remote.{default_remote}.url")

    @attempt_on_decorate("Origin remote")
    def try_origin_url() -> str:
        return _git("config", "--get", "remote.origin.url")

    @attempt_on_decorate("Any available remote URL")
    def try_any_remote_url() -> str:
        stdout = _git("config", "--get-regexp", r"remote\..+\.url")
        iter_urls = (line.split(" ", 1)[1] for line in stdout.splitlines())
        return next(iter_urls, None)

    attempt_on_decorate.raise_if_no_remote_url()
    return attempt_on_decorate.remote_url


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
