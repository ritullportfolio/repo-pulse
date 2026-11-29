"""The only module that runs the `gh` CLI.

Every call goes through a *runner*: a function that takes the argument list
(without the leading "gh") and returns a CompletedProcess. The default runner
shells out to the real binary; tests pass a fake one.
"""

from __future__ import annotations

import json
import dataclasses
import subprocess
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any

from repo_pulse.models import PullRequest, Release

Runner = Callable[[list[str]], "subprocess.CompletedProcess[str]"]

PR_FIELDS = ("number", "title", "author", "createdAt", "reviewDecision", "url")
RELEASE_FIELDS = (
    "tagName", "name", "publishedAt", "createdAt", "isLatest", "isPrerelease", "isDraft",
)
# `gh release view` has no isLatest field.
RELEASE_VIEW_FIELDS = tuple(f for f in RELEASE_FIELDS if f != "isLatest")


class GhError(Exception):
    """A gh invocation failed; the message is safe to show the user."""


def default_runner(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["gh", *args],
        capture_output=True,
        text=True,
        check=False,
    )


def run_gh(args: list[str], runner: Runner | None = None) -> Any:
    """Run `gh <args>` and return its stdout parsed as JSON."""
    runner = runner or default_runner
    try:
        proc = runner(args)
    except FileNotFoundError:
        raise GhError(
            "the gh CLI was not found on PATH. Install it from https://cli.github.com"
        ) from None

    if proc.returncode != 0:
        stderr = (proc.stderr or "").strip()
        if "gh auth login" in stderr or "not logged" in stderr.lower():
            raise GhError("gh is not logged in. Run: gh auth login")
        raise GhError(f"gh failed: {stderr}" if stderr else f"gh exited with code {proc.returncode}")

    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise GhError(f"could not parse gh output as JSON: {exc}") from None


def list_prs(
    repo: str | None,
    state: str = "open",
    limit: int = 20,
    cutoff: datetime | None = None,
    runner: Runner | None = None,
    sort: str | None = None,
    exact_cutoff: bool = False,
) -> list[PullRequest]:
    """List pull requests, newest first. With repo=None, gh uses the current directory's repo.

    With a `cutoff`, GitHub only returns PRs created on or after that UTC date, or,
    with `exact_cutoff`, that UTC second. Either way callers trim to the exact time.
    `sort` adds a search sort qualifier, e.g. "created-asc".
    """
    args = ["pr", "list"]
    if repo:
        args += ["--repo", repo]
    args += ["--state", state, "--limit", str(limit), "--json", ",".join(PR_FIELDS)]
    search = []
    if cutoff is not None:
        utc = cutoff.astimezone(timezone.utc)
        since = utc.strftime("%Y-%m-%dT%H:%M:%SZ") if exact_cutoff else utc.date().isoformat()
        search.append(f"created:>={since}")
    if sort is not None:
        search.append(f"sort:{sort}")
    if search:
        args += ["--search", " ".join(search)]

    data = run_gh(args, runner)
    if not isinstance(data, list):
        raise GhError("unexpected gh output: expected a JSON list of pull requests")
    return [PullRequest.from_gh(item) for item in data]


def list_releases(
    repo: str | None,
    limit: int = 10,
    runner: Runner | None = None,
) -> list[Release]:
    """List releases, newest first. With repo=None, gh uses the current directory's repo."""
    args = ["release", "list"]
    if repo:
        args += ["--repo", repo]
    args += ["--limit", str(limit), "--json", ",".join(RELEASE_FIELDS)]

    data = run_gh(args, runner)
    if not isinstance(data, list):
        raise GhError("unexpected gh output: expected a JSON list of releases")
    return [Release.from_gh(item) for item in data]


def latest_release(repo: str | None, runner: Runner | None = None) -> Release | None:
    """The release GitHub marks as latest, or None if the repo has no releases.

    gh prints "release not found" both for a repo without releases and for a repo
    that doesn't exist, so call this after something that would catch the latter.
    """
    args = ["release", "view"]
    if repo:
        args += ["--repo", repo]
    args += ["--json", ",".join(RELEASE_VIEW_FIELDS)]

    try:
        data = run_gh(args, runner)
    except GhError as exc:
        if str(exc) == "gh failed: release not found":
            return None
        raise
    if not isinstance(data, dict):
        raise GhError("unexpected gh output: expected a JSON object for the latest release")
    return dataclasses.replace(Release.from_gh(data), is_latest=True)
