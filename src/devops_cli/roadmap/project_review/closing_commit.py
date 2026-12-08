"""Offline git readers for item closing commits, first release tags, and touched paths (#5219)."""

from __future__ import annotations

import fnmatch
import re
from collections.abc import Collection, Iterable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

from packaging.version import InvalidVersion, Version
from pydantic import BaseModel, ConfigDict, JsonValue

from devops_cli.config.constants import CONST_ROADMAP_REVIEW_TAG_PATTERN
from devops_cli.roadmap.project_review.git_read import (
    closing_log_args,
    run_git,
    tag_contains_args,
    try_git,
)
from devops_cli.roadmap.project_review.window import Tag

_CLOSING_RE: Final[re.Pattern[str]] = re.compile(
    r"\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)\s+"
    r"(?:(?P<repo>[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+))?#(?P<num>\d+)\b",
    re.IGNORECASE,
)


class ClosingCommitRecord(BaseModel):
    """One first-parent commit parsed with its closing issue numbers and changed paths."""

    model_config = ConfigDict(frozen=True)

    sha: str
    merged_at: datetime
    message: str
    closing_items: tuple[int, ...] = ()
    paths: tuple[str, ...] = ()


class ItemReleaseInfo(BaseModel):
    """Merge commit, first containing release tag (by PEP 440 version), and release timestamp."""

    model_config = ConfigDict(frozen=True)

    item: int
    commit_sha: str
    merged_at: datetime
    release_tag: str | None = None
    release_version: str | None = None
    release_at: datetime | None = None


def parse_version_tag(tag_name: str) -> Version | None:
    """Parse a release tag (`v0.122.0` or `0.122.0`) with `packaging.version.Version`."""
    stripped = tag_name.strip()
    candidate = stripped[1:] if stripped.startswith(("v", "V")) else stripped
    try:
        return Version(candidate)
    except InvalidVersion:
        return None


def first_release_tag(tags: Iterable[str]) -> str | None:
    """Return the lowest `packaging.version` release tag among `tags`, skipping non-version names."""
    ranked: list[tuple[Version, str]] = []
    for raw in tags:
        name = raw.strip()
        if not name:
            continue
        parsed = parse_version_tag(name)
        if parsed is not None:
            ranked.append((parsed, name))
    if not ranked:
        return None
    ranked.sort(key=lambda pair: pair[0])
    return ranked[0][1]


def extract_closing_items(message: str, *, repo: str | None = None) -> tuple[int, ...]:
    """Extract issue numbers closed by `message` (optionally matching `repo` when qualified)."""
    found: list[int] = []
    target_repo = repo.casefold() if repo else None
    for match in _CLOSING_RE.finditer(message):
        qual = match.group("repo")
        if qual and target_repo and qual.casefold() != target_repo:
            continue
        num = int(match.group("num"))
        if num not in found:
            found.append(num)
    return tuple(found)


def parse_closing_log(raw_stdout: str, *, repo: str | None = None) -> list[ClosingCommitRecord]:
    """Parse output of `git log --format=%x1e%H%x1f%ct%x1f%B%x1f --name-only`."""
    records: list[ClosingCommitRecord] = []
    for chunk in raw_stdout.split("\x1e"):
        stripped = chunk.strip()
        if not stripped:
            continue
        parts = stripped.split("\x1f", maxsplit=3)
        if len(parts) < 3:
            continue
        sha = parts[0].strip()
        ts_raw = parts[1].strip()
        message = parts[2].strip()
        paths_raw = parts[3] if len(parts) > 3 else ""
        if not sha or not ts_raw.isdigit():
            continue
        paths = tuple(line.strip() for line in paths_raw.splitlines() if line.strip())
        records.append(
            ClosingCommitRecord(
                sha=sha,
                merged_at=datetime.fromtimestamp(int(ts_raw), tz=UTC),
                message=message,
                closing_items=extract_closing_items(message, repo=repo),
                paths=paths,
            )
        )
    return records


def read_closing_commits(
    checkout: Path,
    *,
    repo: str | None = None,
    since: datetime | None = None,
) -> list[ClosingCommitRecord]:
    """Read first-parent closing commits offline from `checkout`."""
    raw = run_git(checkout, closing_log_args(since=since))
    return parse_closing_log(raw, repo=repo)


def resolve_item_release(
    checkout: Path,
    records: Sequence[ClosingCommitRecord],
    items: Collection[int],
    *,
    tag_times: dict[str, datetime] | None = None,
    tags: Sequence[Tag] = (),
    tag_pattern: str = CONST_ROADMAP_REVIEW_TAG_PATTERN,
) -> dict[int, ItemReleaseInfo]:
    """Map each item in `items` to its closing commit and earliest release tag (0 GitHub calls)."""
    known_times: dict[str, datetime] = {tag.name: tag.created for tag in tags}
    if tag_times:
        known_times.update(tag_times)
    wanted = set(items)
    resolved: dict[int, ItemReleaseInfo] = {}
    for record in records:
        matching = [
            item for item in record.closing_items if item in wanted and item not in resolved
        ]
        if not matching:
            continue
        contains_raw = try_git(checkout, tag_contains_args(record.sha, tag_pattern)) or ""
        first_tag = first_release_tag(contains_raw.splitlines())
        ver_str = str(parse_version_tag(first_tag)) if first_tag is not None else None
        rel_at = known_times.get(first_tag) if first_tag is not None else None
        for item in matching:
            resolved[item] = ItemReleaseInfo(
                item=item,
                commit_sha=record.sha,
                merged_at=record.merged_at,
                release_tag=first_tag,
                release_version=ver_str,
                release_at=rel_at,
            )
    return resolved


def commits_matching_globs(
    records: Sequence[ClosingCommitRecord],
    globs: Sequence[str],
    *,
    start: datetime | None = None,
    end: datetime | None = None,
) -> list[dict[str, JsonValue]]:
    """Summarize commits touching `globs` within `(start, end]` alongside their closing items."""
    matched: list[dict[str, JsonValue]] = []
    for record in records:
        if start is not None and record.merged_at <= start:
            continue
        if end is not None and record.merged_at > end:
            continue
        touched = [
            path
            for path in record.paths
            if any(fnmatch.fnmatch(path, pattern) for pattern in globs)
        ]
        if not touched:
            continue
        paths_json: list[JsonValue] = list(touched)
        items_json: list[JsonValue] = list(record.closing_items)
        matched.append(
            {
                "sha": record.sha[:12],
                "merged_at": record.merged_at.isoformat(),
                "paths": paths_json,
                "closing_items": items_json,
            }
        )
    return matched


__all__ = [
    "ClosingCommitRecord",
    "ItemReleaseInfo",
    "commits_matching_globs",
    "extract_closing_items",
    "first_release_tag",
    "parse_closing_log",
    "parse_version_tag",
    "read_closing_commits",
    "resolve_item_release",
]
