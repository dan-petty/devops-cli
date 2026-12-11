"""Read-only sweep corpus, Valkey judge memory, and record builders (#6569)."""

from __future__ import annotations

import hashlib
import logging
import re
from collections.abc import Callable, Sequence
from datetime import UTC, date, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, TypeAdapter

from devops_cli.config.constants import (
    CONST_RESEARCH_DAILY_TOKENS_TTL_SECONDS,
    CONST_RESEARCH_JUDGED_TTL_SECONDS,
    CONST_VALKEY_RESEARCH_PREFIX,
)
from devops_cli.research.models import (
    AdvisoryFinding,
    Component,
    Inventory,
    ReleaseReport,
)
from devops_cli.valkey.tiered import TieredMapping

logger = logging.getLogger(__name__)

_OSV_URL = "https://osv.dev/vulnerability/{id}"
_GITHUB_ADVISORY_URL = "https://github.com/advisories/{id}"
_BOOL_ADAPTER: TypeAdapter[bool] = TypeAdapter(bool)
_INT_ADAPTER: TypeAdapter[int] = TypeAdapter(int)


class SweepJudgeRecord(BaseModel):
    """One non-actionable advisory finding or release row passed to the research judge (#6569)."""

    model_config = ConfigDict(frozen=True)

    id: str
    text: str
    urls: tuple[str, ...] = ()
    component: Component | None = None
    advisory_id: str = ""


def record_text_hash(text: str) -> str:
    """Short stable SHA-256 digest of a record's text."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def judged_cache_key(record_id: str, text: str) -> str:
    """Cache subkey combining record id and text hash so changed text re-judges."""
    return f"judged:{record_id}:{record_text_hash(text)}"


def daily_tokens_cache_key(day: date | None = None) -> str:
    """Cache subkey for UTC daily judge token spend."""
    target = day if day is not None else datetime.now(UTC).date()
    return f"tokens:{target.isoformat()}"


class SweepJudgeMemory:
    """Two `TieredMapping` instances over cache Valkey for judged records (30d) and daily tokens (2d)."""

    def __init__(self, *, prefix: str = CONST_VALKEY_RESEARCH_PREFIX) -> None:
        self.judged: TieredMapping[bool] = TieredMapping(
            prefix,
            _BOOL_ADAPTER,
            ttl=CONST_RESEARCH_JUDGED_TTL_SECONDS,
        )
        self.daily_tokens: TieredMapping[int] = TieredMapping(
            prefix,
            _INT_ADAPTER,
            ttl=CONST_RESEARCH_DAILY_TOKENS_TTL_SECONDS,
        )

    def is_judged(self, record_id: str, text: str) -> bool:
        """Whether `(record_id, text)` was already judged within the 30-day cache window."""
        return bool(self.judged.get(judged_cache_key(record_id, text), False))

    def mark_judged(self, record_id: str, text: str) -> None:
        """Record `(record_id, text)` as judged for 30 days."""
        self.judged[judged_cache_key(record_id, text)] = True

    def tokens_used(self, day: date | None = None) -> int:
        """Judge tokens already spent on UTC `day` across previous sweeps."""
        return int(self.daily_tokens.get(daily_tokens_cache_key(day), 0))

    def add_tokens(self, tokens: int, day: date | None = None) -> int:
        """Add `tokens` to the UTC daily count and return the new total."""
        current = self.tokens_used(day)
        if tokens <= 0:
            return current
        updated = current + tokens
        self.daily_tokens[daily_tokens_cache_key(day)] = updated
        return updated


def _default_rag_search(query: str, limit: int = 5) -> list[dict[str, Any]]:
    """Query the RAG code index using the same retrieval path as `devops ai rag-query`."""
    from devops_cli.ai.rag.indexer import resolve_rag_components
    from devops_cli.ai.rag.retriever import SemanticRetriever
    from devops_cli.exceptions.base import DevOpsCLIError

    try:
        qdrant, embedder, code_coll, docs_coll = resolve_rag_components()
        if not qdrant.is_alive():
            return []
        retriever = SemanticRetriever(
            qdrant=qdrant,
            embedder=embedder,
            code_collection=code_coll,
            docs_collection=docs_coll,
            default_top_k=limit,
        )
        hits = retriever.search(query, top_k=limit)
    except (DevOpsCLIError, OSError, RuntimeError, ValueError) as exc:
        logger.debug("Sweep corpus RAG search unavailable: %s", exc)
        return []
    return [
        {
            "file": hit.chunk.file_path,
            "content": hit.chunk.content,
            "score": hit.score,
            "project": hit.chunk.project_name,
        }
        for hit in hits
    ]


class SweepCorpus:
    """Read-only corpus over run records, pin inventory, and RAG code search (#6569)."""

    def __init__(
        self,
        records: Sequence[SweepJudgeRecord],
        *,
        inventory: Inventory | None = None,
        findings: Sequence[AdvisoryFinding] = (),
        search_fn: Callable[[str, int], list[dict[str, Any]]] | None = None,
    ) -> None:
        self._by_id: dict[str, str] = {}
        urls: set[str] = set()
        for record in records:
            self._by_id[record.id] = record.text
            if record.advisory_id:
                self._by_id.setdefault(record.advisory_id, record.text)
            urls.update(record.urls)
        self._urls = frozenset(urls)
        if inventory is not None:
            self._components = list(inventory.components)
        else:
            seen: dict[tuple[str, str, str, str, int], Component] = {}
            for finding in findings:
                comp = finding.component
                seen[(comp.ecosystem.value, comp.name, comp.version, comp.file, comp.line)] = comp
            self._components = list(seen.values())
        self._search_fn = search_fn or _default_rag_search

    def record_text(self, record_id: str) -> str | None:
        """Return stored text for `record_id`, or None when absent."""
        return self._by_id.get(record_id)

    def holds_url(self, url: str) -> bool:
        """Return whether `url` appears in the run's records."""
        return url in self._urls

    def stored_texts(self, query: str, regex: bool = False) -> list[str]:
        """Return deduplicated stored record texts matching `query`."""
        unique_texts = list(dict.fromkeys(self._by_id.values()))
        if regex:
            try:
                pattern = re.compile(query)
            except re.error:
                return []
            return [text for text in unique_texts if pattern.search(text)]
        needle = query.lower()
        return [text for text in unique_texts if needle in text.lower()]

    def components(self) -> list[Component]:
        """Return the project's pinned component inventory."""
        return list(self._components)

    def search(self, query: str, limit: int = 5) -> list[dict[str, Any]]:
        """Search repository code via the RAG index."""
        return self._search_fn(query, limit)


def _advisory_urls(finding: AdvisoryFinding) -> tuple[str, ...]:
    template = _GITHUB_ADVISORY_URL if finding.source == "GitHub" else _OSV_URL
    ids = [finding.advisory_id, *finding.aliases]
    return tuple(template.format(id=aid) for aid in ids)


def _finding_source_id(finding: AdvisoryFinding) -> str:
    comp = finding.component
    return f"{comp.ecosystem.value}:{comp.name}@{comp.version}:{finding.advisory_id}"


def build_judge_records(
    unfiled_findings: Sequence[AdvisoryFinding],
    releases: ReleaseReport | None,
) -> list[SweepJudgeRecord]:
    """Build deterministic `SweepJudgeRecord` objects from unfiled findings and release rows."""
    records: list[SweepJudgeRecord] = []
    seen_ids: set[str] = set()

    for finding in unfiled_findings:
        rec_id = _finding_source_id(finding)
        if rec_id in seen_ids:
            continue
        seen_ids.add(rec_id)
        comp = finding.component
        text = (
            f"Advisory {finding.advisory_id} ({finding.severity}) for "
            f"{comp.ecosystem.value}:{comp.name}@{comp.version}: {finding.summary} "
            f"Affected: {finding.affected_range}. Fixed: {finding.fixed_version or 'none'}."
        )
        records.append(
            SweepJudgeRecord(
                id=rec_id,
                text=text,
                urls=_advisory_urls(finding),
                component=comp,
                advisory_id=finding.advisory_id,
            )
        )

    if releases is not None:
        for row in releases.renovate:
            if not row.behind or not row.new_version:
                continue
            rec_id = f"release:renovate:{row.name}@{row.current_version}->{row.new_version}"
            if rec_id in seen_ids:
                continue
            seen_ids.add(rec_id)
            urls = (row.release_notes_url,) if row.release_notes_url else ()
            text = (
                f"Release update for {row.name}: pinned {row.current_version}, "
                f"available {row.new_version}. Notes: {row.release_notes_url or 'none'}."
            )
            records.append(SweepJudgeRecord(id=rec_id, text=text, urls=urls))

        for eol in releases.eol:
            if not eol.is_eol:
                continue
            rec_id = f"release:eol:{eol.name}@{eol.version}"
            if rec_id in seen_ids:
                continue
            seen_ids.add(rec_id)
            text = (
                f"Lifecycle status for {eol.name}@{eol.version} ({eol.product}): "
                f"status={eol.status}, eol_from={eol.eol_from or 'unknown'}."
            )
            records.append(SweepJudgeRecord(id=rec_id, text=text))

    return records
