"""Collectors for ingesting security notices and curated documentation into `ResearchStore` (#3913)."""

from __future__ import annotations

import html
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal, assert_never

import feedparser  # type: ignore[import-untyped]
import httpx2
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from devops_cli.ai.page_text import PageText, fetch_page_text
from devops_cli.config.defaults import (
    DEFAULT_PAGE_TEXT_MAX_CHARS,
    DEFAULT_RESEARCH_INGEST_MAX_BYTES,
    DEFAULT_RESEARCH_INGEST_TIMEOUT_SECONDS,
)
from devops_cli.core.repo import resolve_store_path
from devops_cli.core.validation import is_loopback_or_private_host
from devops_cli.dry_run.requests import PlannedRequest
from devops_cli.exceptions.base import DevOpsCLIError
from devops_cli.exceptions.research import ResearchSourceError
from devops_cli.exceptions.security import ResponseTooLargeError
from devops_cli.git.operations import clone_repo, pull_tracking
from devops_cli.http.public_api import public_api_client, read_json
from devops_cli.research.sources import (
    ResearchSource,
    SourceKind,
    SourceList,
    validate_allowed_url,
)

if TYPE_CHECKING:
    from devops_cli.ai.research.store import ResearchStore
    from devops_cli.config.settings import Settings

_HTML_TAG_RE = re.compile(r"<[^>]+>")
_SAFE_SLUG_RE = re.compile(r"[^a-zA-Z0-9._-]+")
_HTTP_OK = 200
_CHUNK_SIZE = 65536


class JsonFeedItem(BaseModel):
    """Subset of a JSON Feed 1.0/1.1 entry."""

    model_config = ConfigDict(extra="ignore")

    id: str = ""
    url: str = ""
    title: str = ""
    content_text: str = ""
    content_html: str = ""
    summary: str = ""
    date_published: str = ""
    date_modified: str = ""


class JsonFeedDocument(BaseModel):
    """Subset of a JSON Feed 1.0/1.1 document."""

    model_config = ConfigDict(extra="ignore")

    title: str = ""
    items: list[JsonFeedItem] = Field(default_factory=list)


class CsafTracking(BaseModel):
    """CSAF `document.tracking` identity and release dates."""

    model_config = ConfigDict(extra="ignore")

    id: str
    current_release_date: str = ""
    initial_release_date: str = ""


class CsafNote(BaseModel):
    """CSAF narrative note block."""

    model_config = ConfigDict(extra="ignore")

    category: str = ""
    title: str = ""
    text: str = ""


class CsafMetadata(BaseModel):
    """CSAF `document` metadata section."""

    model_config = ConfigDict(extra="ignore")

    title: str = ""
    tracking: CsafTracking
    notes: list[CsafNote] = Field(default_factory=list)


class CsafVulnerability(BaseModel):
    """CSAF vulnerability identifier summary."""

    model_config = ConfigDict(extra="ignore")

    cve: str = ""
    title: str = ""


class CsafDocument(BaseModel):
    """CSAF 2.0 advisory document subset parsed from upstream JSON files."""

    model_config = ConfigDict(extra="ignore")

    document: CsafMetadata
    vulnerabilities: list[CsafVulnerability] = Field(default_factory=list)


class IngestSourceResult(BaseModel):
    """Outcome of ingesting one configured source."""

    model_config = ConfigDict(frozen=True)

    source_id: str
    kind: SourceKind
    url: str
    points_upserted: int = 0
    status: Literal["ok", "failed"] = "ok"
    reason: str = ""


class IngestReport(BaseModel):
    """Aggregate report returned by `ingest_sources` and `devops research ingest`."""

    model_config = ConfigDict(frozen=True)

    results: list[IngestSourceResult] = Field(default_factory=list)
    total_points: int = 0
    failures: int = 0


def _strip_html(raw: str) -> str:
    """Convert HTML fragments to plain text with collapsed whitespace."""
    if not raw:
        return ""
    unescaped = html.unescape(_HTML_TAG_RE.sub(" ", raw))
    return " ".join(unescaped.split())


def _safe_slug(source_id: str) -> str:
    """Normalise a source identifier into a safe directory name."""
    cleaned = _SAFE_SLUG_RE.sub("_", source_id).strip("._-")
    return cleaned or "source"


def _resolve_item_url(candidate: str, fallback: str) -> str:
    """Use `candidate` when it is a public HTTP(S) URL, else `fallback`."""
    cleaned = candidate.strip()
    if not cleaned:
        return fallback
    try:
        parsed = httpx2.URL(cleaned)
    except httpx2.InvalidURL:
        return fallback
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.host:
        return fallback
    if is_loopback_or_private_host(parsed.host):
        return fallback
    return str(parsed)


def _format_notice_text(
    *,
    title: str,
    published: str,
    body: str,
    fallback_title: str = "",
) -> str:
    """Assemble consistent plain-text content for a notice or advisory point."""
    if not title.strip() and not body.strip():
        return ""
    heading = title.strip() or fallback_title.strip()
    parts = [
        part
        for part in (heading, f"Published: {published}" if published else "", body.strip())
        if part
    ]
    return "\n\n".join(parts)[:DEFAULT_PAGE_TEXT_MAX_CHARS]


def _read_public_bytes(url: str, *, source_id: str, max_bytes: int) -> bytes:
    """Fetch raw bytes from a public endpoint while enforcing `max_bytes` before buffering."""
    too_large = ResponseTooLargeError(f"{source_id} answered with more than {max_bytes} bytes")
    with public_api_client(DEFAULT_RESEARCH_INGEST_TIMEOUT_SECONDS) as client:
        with client.stream("GET", url) as response:
            if response.status_code != _HTTP_OK:
                raise ResearchSourceError(f"{source_id} returned status {response.status_code}")
            if int(response.headers.get("content-length", "0") or 0) > max_bytes:
                raise too_large
            chunks: list[bytes] = []
            total = 0
            for chunk in response.iter_bytes(chunk_size=_CHUNK_SIZE):
                total += len(chunk)
                if total > max_bytes:
                    raise too_large
                chunks.append(chunk)
    return b"".join(chunks)


def ingest_json_feed(
    source: ResearchSource,
    store: ResearchStore,
    *,
    allowed_hosts: frozenset[str],
    max_bytes: int = DEFAULT_RESEARCH_INGEST_MAX_BYTES,
    now: datetime | None = None,
) -> int:
    """Fetch a JSON feed and upsert each item as a `PageText` into `store`."""
    validated_url = validate_allowed_url(source.url, allowed_hosts, label=source.id)
    with public_api_client(DEFAULT_RESEARCH_INGEST_TIMEOUT_SECONDS) as client:
        answer = read_json(client, "GET", validated_url, source=source.id, max_bytes=max_bytes)
    feed = JsonFeedDocument.model_validate(answer.data)
    fetched_at = now or datetime.now(UTC)
    upserted = 0
    for item in feed.items:
        body = item.content_text.strip() or _strip_html(item.content_html) or item.summary.strip()
        text = _format_notice_text(
            title=item.title,
            published=item.date_modified or item.date_published,
            body=body,
            fallback_title=item.id,
        )
        if not text:
            continue
        fallback = f"{validated_url}#{item.id or upserted}"
        item_url = _resolve_item_url(item.url, fallback)
        page = PageText(source_url=item_url, text=text, fetched_at=fetched_at, truncated=False)
        store.upsert(page, question=source.id)
        upserted += 1
    return upserted


def _rss_entry_body(entry: Any) -> str:
    """Extract readable text from an RSS/Atom entry parsed by `feedparser`."""
    raw = str(dict.get(entry, "summary") or dict.get(entry, "description") or "")
    content = dict.get(entry, "content")
    if not raw and isinstance(content, list) and content:
        first = content[0]
        if isinstance(first, dict):
            raw = str(first.get("value") or "")
    return _strip_html(raw)


def ingest_rss_feed(
    source: ResearchSource,
    store: ResearchStore,
    *,
    allowed_hosts: frozenset[str],
    max_bytes: int = DEFAULT_RESEARCH_INGEST_MAX_BYTES,
    now: datetime | None = None,
) -> int:
    """Fetch raw feed bytes within `max_bytes`, parse offline with `feedparser`, and upsert."""
    validated_url = validate_allowed_url(source.url, allowed_hosts, label=source.id)
    raw_bytes = _read_public_bytes(validated_url, source_id=source.id, max_bytes=max_bytes)
    parsed = feedparser.parse(raw_bytes)
    entries = list(parsed.get("entries") or [])
    if parsed.get("bozo") and not entries:
        raise ResearchSourceError(
            f"Invalid RSS/Atom feed for {source.id}: {parsed.get('bozo_exception')}"
        )
    fetched_at = now or datetime.now(UTC)
    upserted = 0
    for entry in entries:
        title = str(dict.get(entry, "title") or "")
        published = str(dict.get(entry, "updated") or dict.get(entry, "published") or "")
        entry_id = str(dict.get(entry, "id") or dict.get(entry, "link") or upserted)
        text = _format_notice_text(
            title=title,
            published=published,
            body=_rss_entry_body(entry),
            fallback_title=entry_id,
        )
        if not text:
            continue
        fallback = f"{validated_url}#{entry_id}"
        item_url = _resolve_item_url(str(dict.get(entry, "link") or ""), fallback)
        page = PageText(source_url=item_url, text=text, fetched_at=fetched_at, truncated=False)
        store.upsert(page, question=source.id)
        upserted += 1
    return upserted


def _csaf_repo_dir(source_id: str, store_dir: Path | None) -> Path:
    """Resolve the local checkout path outside the target repository tree."""
    slug = _safe_slug(source_id)
    explicit = (store_dir / slug) if store_dir is not None else None
    return resolve_store_path(Path("research") / "sources" / slug, explicit=explicit)


def _format_csaf_text(doc: CsafDocument) -> str:
    """Render key CSAF fields and notes into concise searchable text."""
    meta = doc.document
    cves = ", ".join(v.cve for v in doc.vulnerabilities if v.cve)
    notes = "\n".join(n.text.strip() for n in meta.notes if n.text.strip())
    body = f"CVEs: {cves}\n{notes}".strip() if cves else notes
    return _format_notice_text(
        title=meta.title or meta.tracking.id,
        published=meta.tracking.current_release_date or meta.tracking.initial_release_date,
        body=body,
        fallback_title=meta.tracking.id,
    )


def ingest_csaf_git(
    source: ResearchSource,
    store: ResearchStore,
    *,
    allowed_hosts: frozenset[str],
    store_dir: Path | None = None,
    now: datetime | None = None,
) -> int:
    """Clone or pull a CSAF repository under `resolve_store_path` and upsert advisories."""
    validated_url = validate_allowed_url(source.url, allowed_hosts, label=source.id)
    checkout_dir = _csaf_repo_dir(source.id, store_dir)
    if (checkout_dir / ".git").exists():
        pull_tracking(checkout_dir)
    else:
        checkout_dir.parent.mkdir(parents=True, exist_ok=True)
        clone_repo(validated_url, checkout_dir)

    fetched_at = now or datetime.now(UTC)
    upserted = 0
    for path in sorted(checkout_dir.rglob("*.json")):
        if ".git" in path.parts or path.is_symlink():
            continue
        try:
            doc = CsafDocument.model_validate_json(path.read_text(encoding="utf-8"))
        except OSError, ValidationError:
            continue
        text = _format_csaf_text(doc)
        if not text:
            continue
        advisory_url = f"{validated_url}#{doc.document.tracking.id}"
        page = PageText(source_url=advisory_url, text=text, fetched_at=fetched_at, truncated=False)
        store.upsert(page, question=source.id)
        upserted += 1
    return upserted


def ingest_curated_page(
    source: ResearchSource,
    store: ResearchStore,
    *,
    allowed_hosts: frozenset[str],
    max_chars: int = DEFAULT_PAGE_TEXT_MAX_CHARS,
    settings: Settings | None = None,
) -> int:
    """Fetch a curated documentation page via `fetch_page_text` and store one point."""
    validated_url = validate_allowed_url(source.url, allowed_hosts, label=source.id)
    page = fetch_page_text(validated_url, max_chars=max_chars, settings=settings)
    store.upsert(page, question=source.id)
    return 1


def _dispatch_source(
    source: ResearchSource,
    store: ResearchStore,
    *,
    allowed_hosts: frozenset[str],
    store_dir: Path | None,
    settings: Settings | None,
    max_bytes: int,
    now: datetime | None,
) -> int:
    """Dispatch one curated source to its collector."""
    match source.kind:
        case SourceKind.JSON_FEED:
            return ingest_json_feed(
                source, store, allowed_hosts=allowed_hosts, max_bytes=max_bytes, now=now
            )
        case SourceKind.RSS_FEED:
            return ingest_rss_feed(
                source, store, allowed_hosts=allowed_hosts, max_bytes=max_bytes, now=now
            )
        case SourceKind.CSAF_GIT:
            return ingest_csaf_git(
                source, store, allowed_hosts=allowed_hosts, store_dir=store_dir, now=now
            )
        case SourceKind.CURATED_PAGE:
            return ingest_curated_page(
                source, store, allowed_hosts=allowed_hosts, settings=settings
            )
        case _ as unreachable:
            assert_never(unreachable)


def _planned_request(source: ResearchSource) -> PlannedRequest:
    """Build the planned external request entry for one curated source."""
    match source.kind:
        case SourceKind.JSON_FEED | SourceKind.RSS_FEED:
            return PlannedRequest(method="GET", target=source.url)
        case SourceKind.CSAF_GIT:
            return PlannedRequest(
                method="GIT",
                target=source.url,
                argv=("git", "clone", "--", source.url, "<store-dir>"),
            )
        case SourceKind.CURATED_PAGE:
            return PlannedRequest(method="BROWSE", target=source.url)
        case _ as unreachable:
            assert_never(unreachable)


def ingest_dry_run(source_list: SourceList) -> list[PlannedRequest]:
    """Build deterministic planned requests for `--dry-run` without fetching."""
    return [_planned_request(src) for src in source_list.sources]


def ingest_sources(
    source_list: SourceList,
    store: ResearchStore,
    *,
    store_dir: Path | None = None,
    settings: Settings | None = None,
    max_bytes: int = DEFAULT_RESEARCH_INGEST_MAX_BYTES,
    now: datetime | None = None,
) -> IngestReport:
    """Ingest all sources in `source_list` into `store`, collecting per-source outcomes."""
    allowed_hosts = source_list.allowed_hosts
    results: list[IngestSourceResult] = []
    total_points = 0
    failures = 0
    for source in source_list.sources:
        try:
            count = _dispatch_source(
                source,
                store,
                allowed_hosts=allowed_hosts,
                store_dir=store_dir,
                settings=settings,
                max_bytes=max_bytes,
                now=now,
            )
            results.append(
                IngestSourceResult(
                    source_id=source.id,
                    kind=source.kind,
                    url=source.url,
                    points_upserted=count,
                )
            )
            total_points += count
        except (DevOpsCLIError, httpx2.HTTPError, OSError, ValidationError) as exc:
            failures += 1
            results.append(
                IngestSourceResult(
                    source_id=source.id,
                    kind=source.kind,
                    url=source.url,
                    status="failed",
                    reason=str(exc),
                )
            )
    return IngestReport(results=results, total_points=total_points, failures=failures)
