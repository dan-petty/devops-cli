"""Curated research notice feeds and documentation source configuration (#3913)."""

from __future__ import annotations

import tomllib
from enum import StrEnum
from pathlib import Path
from typing import Final

import httpx2
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from devops_cli.core.validation import is_loopback_or_private_host
from devops_cli.exceptions.research import ResearchSourceError
from devops_cli.exceptions.security import SSRFBlockedError

SOURCES_FILE: Final[str] = ".devops/research-sources.toml"
_ALLOWED_SCHEMES: Final[frozenset[str]] = frozenset({"http", "https"})


class SourceKind(StrEnum):
    """Supported ingestion source types for the research store."""

    JSON_FEED = "json_feed"
    RSS_FEED = "rss_feed"
    CSAF_GIT = "csaf_git"
    CURATED_PAGE = "curated_page"


def _validate_public_url(url: str, *, label: str = "source URL") -> httpx2.URL:
    """Parse `url` and reject unsupported schemes or non-public hosts."""
    text = url.strip()
    if not text:
        raise ResearchSourceError(f"Empty {label} in {SOURCES_FILE}.")
    try:
        parsed = httpx2.URL(text)
    except httpx2.InvalidURL as exc:
        raise ResearchSourceError(f"Invalid {label} '{text}': {exc}") from exc
    if parsed.scheme.lower() not in _ALLOWED_SCHEMES or not parsed.host:
        raise ResearchSourceError(f"Unsupported URL scheme or missing host in {label}: '{text}'.")
    if is_loopback_or_private_host(parsed.host):
        raise SSRFBlockedError(
            text,
            reason=f"Refused non-public host '{parsed.host}' in {label}.",
        )
    return parsed


def validate_allowed_url(
    url: str,
    allowed_hosts: frozenset[str],
    *,
    label: str = "source URL",
) -> str:
    """Validate that `url` is public and its host belongs to `allowed_hosts`."""
    parsed = _validate_public_url(url, label=label)
    host = parsed.host.lower()
    normalised_allow = {item.lower() for item in allowed_hosts}
    if host not in normalised_allow:
        raise ResearchSourceError(f"Host '{host}' is not in the configured research allow-list.")
    return str(parsed)


class ResearchSource(BaseModel):
    """One curated notice feed, CSAF repository, or documentation page."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    kind: SourceKind
    url: str
    licence: str = "not stated"

    @field_validator("id", "licence")
    @classmethod
    def _non_empty(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("must not be blank")
        return stripped

    @field_validator("url")
    @classmethod
    def _public_url(cls, value: str) -> str:
        parsed = _validate_public_url(value)
        return str(parsed)


class SourceList(BaseModel):
    """Parsed contents of `.devops/research-sources.toml`."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    sources: list[ResearchSource] = Field(default_factory=list)

    @property
    def allowed_hosts(self) -> frozenset[str]:
        """Lowercase hostnames extracted from all configured sources."""
        return frozenset(httpx2.URL(src.url).host.lower() for src in self.sources)


def _check_duplicate_ids(sources: list[ResearchSource]) -> None:
    """Refuse duplicate source identifiers in the configuration file."""
    seen: set[str] = set()
    for src in sources:
        if src.id in seen:
            raise ResearchSourceError(f"Duplicate source id '{src.id}' in {SOURCES_FILE}.")
        seen.add(src.id)


def read_source_list(root: Path, *, missing_ok: bool = False) -> SourceList:
    """Read and validate `.devops/research-sources.toml` under `root`."""
    path = root / SOURCES_FILE
    if not path.is_file():
        if missing_ok:
            return SourceList()
        raise ResearchSourceError(f"Missing research sources file: {path}.")
    try:
        raw = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise ResearchSourceError(f"Could not read {SOURCES_FILE}: {exc}") from exc
    try:
        parsed = SourceList.model_validate(raw)
    except ValidationError as exc:
        for err in exc.errors():
            cause = err.get("ctx", {}).get("error")
            if isinstance(cause, SSRFBlockedError):
                raise cause from exc
        raise ResearchSourceError(f"Invalid entry in {SOURCES_FILE}: {exc}") from exc
    _check_duplicate_ids(parsed.sources)
    return parsed
