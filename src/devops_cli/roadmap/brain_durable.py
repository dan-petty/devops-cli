"""The entries tier of a brain read: the durable entries and the own pending proposals (#9692).

Decision 5 of #9643 sets the design. The tier keeps the readable entries of each scope in a process
cache. A call reads the revision counters of `brain-rev` with one `HGETALL` and reads the entries
hash of a scope again only when the rev of the scope changed, at most once in 30 s for each scope.
A change of the field `purged_at` reloads each scope at once. The cache holds text only and keeps
to the byte budget of the entries (`roadmap.brain.entries_bytes_max`).

A read filters by `allowed_visibility`, then by `state` and `review_state`, ranks with BM25
(`devops_cli.ai.lexical.bm25_scores`) and gives each hit in the hit form: the tier, the scope,
`entry:<id>`, title, snippet, links, kind, the decision mark, visibility, validity, state,
`review_state`, origin class and marks. A decision entry is a claim and never a rule. The body of a
hit is one JSON string inside a fenced data block that names the origin, so no body can close the
block, and the snippet is escaped the same way.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from itertools import accumulate
from typing import Any, Final

from devops_cli.ai.lexical import bm25_scores, tokenize
from devops_cli.ai.vector_similarity import cosine_similarity
from devops_cli.config.constants import CONST_RAG_RRF_K
from devops_cli.config.defaults import DEFAULT_ROADMAP_BRAIN_ENTRIES_BYTES_MAX
from devops_cli.config.settings import RoadmapBrainConfig, load_settings
from devops_cli.exceptions import DevOpsCLIError
from devops_cli.exceptions.validation import ValidationError
from devops_cli.roadmap.brain_gate import GateOrigin
from devops_cli.roadmap.brain_pending import read_field
from devops_cli.roadmap.brain_store import (
    CONTENT_OPS,
    ID_RE,
    OWNER_SCOPE,
    deny_key,
    entries_of,
    hash_fields,
    is_record_link,
    pending_key,
    rev_key,
    store_client,
)
from devops_cli.roadmap.brain_visibility import Purpose, Reader, allowed_visibility

logger = logging.getLogger(__name__)

TIER_ENTRIES: Final = "entries"
TIER_PENDING: Final = "pending"
CLAIM_MARK: Final = "claim, not a rule"
_RELOAD_SECONDS: Final[float] = 30.0
_PURGED_FIELD: Final = "purged_at"
_SNIPPET_CHARS: Final[int] = 240
_UNREADABLE_REVIEW: Final = "refused"
_ACTIVE: Final = "active"
DIGEST_MAX_CHARS: Final[int] = 8_000
DIGEST_KIND_ORDER: Final[tuple[str, ...]] = (
    "lesson",
    "decision",
    "environment",
    "insight",
    "reference",
)
LIST_FIELDS: Final[tuple[str, ...]] = (
    "identifier",
    "scope",
    "rev",
    "kind",
    "title",
    "state",
    "review_state",
    "visibility",
    "origin_class",
    "client",
    "harness",
    "updated_at",
    "record",
)
LIST_DEFAULT_FIELDS: Final[tuple[str, ...]] = (
    "identifier",
    "scope",
    "rev",
    "kind",
    "title",
    "state",
    "review_state",
    "visibility",
)
LIST_MAX_LIMIT: Final[int] = 200
# The most characters of the rows of one page, as JSON. The field `record` gives the whole entry, and
# 200 of the largest entries do not fit in one answer of the brain endpoint
# (`CONST_MCP_MAX_BRAIN_OUTPUT_CHARS`). The rest of that answer is for the deny records (#11657).
LIST_MAX_CHARS: Final[int] = 1_000_000
# The fields of a row of `own_ids`. `repository` is empty for an entry that is no note, and then
# `harness` names no harness of a note.
ID_FIELDS: Final[tuple[str, ...]] = (
    "identifier",
    "scope",
    "rev",
    "state",
    "adapter",
    "repository",
    "harness",
    "kind",
    "recorded",
)
# What a hit says of the origin of a note.
_NOTE_NAMES: Final = ("repository", "harness", "adapter")
_PENDING: Final = "pending"
SELF: Final = "self"
# The share of words that two entries hold in common before the collapse treats them as one hit.
DUPLICATE_JACCARD: Final[float] = 0.8
# The most hits that the dense arm adds to the fusion.
_DENSE_TOP: Final[int] = 25


class _Loaded:
    """The entries of one scope as they were read, with the rev of that read."""

    __slots__ = ("entries", "loaded_at", "purged", "rev", "size")

    def __init__(
        self, entries: dict[str, dict[str, Any]], rev: str, purged: str, loaded_at: float
    ) -> None:
        self.entries = entries
        self.rev = rev
        self.purged = purged
        self.loaded_at = loaded_at
        self.size = sum(len(json.dumps(entry)) for entry in entries.values())


class EntriesCache:
    """The readable entries of the scopes, by scope, kept in the process (decision 5 of #9643)."""

    def __init__(
        self, *, clock: Callable[[], float] = time.monotonic, budget_bytes: int | None = None
    ) -> None:
        self._clock = clock
        self._budget = (
            DEFAULT_ROADMAP_BRAIN_ENTRIES_BYTES_MAX if budget_bytes is None else budget_bytes
        )
        self._scopes: dict[str, _Loaded] = {}
        self._lock = threading.Lock()

    def read(self, client: Any, scopes: Sequence[str]) -> dict[str, dict[str, dict[str, Any]]]:
        """The entries of each of `scopes`, by identifier. A store that does not answer raises
        `BrainStoreError`."""
        with self._lock:
            revs = hash_fields(rev_key(), client=client)
            purged = _text(revs.get(_PURGED_FIELD))
            now = self._clock()
            found: dict[str, dict[str, dict[str, Any]]] = {}
            for scope in dict.fromkeys(scope.casefold() for scope in scopes):
                rev = _text(revs.get(scope))
                held = self._scopes.get(scope)
                stale = held is not None and (
                    held.purged != purged
                    or (rev != held.rev and now - held.loaded_at >= _RELOAD_SECONDS)
                )
                if held is None or stale:
                    held = _Loaded(entries_of(scope, client=client), rev, purged, now)
                    self._scopes[scope] = held
                found[scope] = held.entries
            self._trim(keep=set(found))
            return found

    def _trim(self, *, keep: set[str]) -> None:
        """Drop the scopes that were read longest ago until the cache fits its budget. A scope of
        the current read stays, because the store caps already bound it."""
        total = sum(held.size for held in self._scopes.values())
        for scope in sorted(self._scopes, key=lambda name: self._scopes[name].loaded_at):
            if total <= self._budget:
                return
            if scope not in keep:
                total -= self._scopes.pop(scope).size


_CACHE = EntriesCache()
_EMBEDDER: tuple[float, Any] | None = None
_EMBEDDER_LOCK = threading.Lock()


def reset_entries_cache() -> None:
    """Forget the entries and the embedder of the process, as a test or a purge does."""
    global _CACHE, _EMBEDDER
    _CACHE = EntriesCache()
    with _EMBEDDER_LOCK:
        _EMBEDDER = None


def search_entries(
    text: str,
    reader: Reader,
    *,
    client: Any = None,
    cache: EntriesCache | None = None,
    config: RoadmapBrainConfig | None = None,
    embedder: Any = None,
) -> list[dict[str, Any]]:
    """The hits of the durable entries and of the own pending proposals that match `text`, best
    first. BM25 ranks them. `roadmap.brain.dense` adds the dense arm and fuses the two orders,
    `collapse_duplicates` joins near-duplicates, and `group_by_file` joins the hits of one file.
    A store that does not answer raises `BrainStoreError`."""
    if not text.strip():
        return []
    connection = client or store_client()
    settings = config or load_settings().roadmap.brain
    scopes = _scopes(reader)
    loaded = (cache or _CACHE).read(connection, scopes)
    candidates: list[dict[str, Any]] = []
    for scope in scopes:
        rule = allowed_visibility(reader, scope)
        if rule is None:
            continue
        for entry in loaded[scope.casefold()].values():
            if _readable(entry) and rule.admits(entry):
                candidates.append(hit_of(entry, TIER_ENTRIES, scope))
        candidates.extend(_pending(connection, reader, scope))
    haystacks = [_haystack(hit) for hit in candidates]
    order = [match.index for match in bm25_scores(text, haystacks)]
    if settings.dense and candidates:
        order = _dense_order(text, haystacks, order, settings, embedder)
    hits = [candidates[index] for index in order]
    if settings.collapse_duplicates:
        hits = _collapse(hits)
    if settings.group_by_file:
        hits = _group_by_file(hits)
    return hits


def fuse_rankings(rankings: Sequence[Sequence[int]]) -> list[int]:
    """The positions of `rankings` in the order of their reciprocal rank fusion (k=61), a position
    of an earlier list first on a tie."""
    from qdrant_client.http.models import ScoredPoint
    from qdrant_client.hybrid.fusion import reciprocal_rank_fusion

    lists = [
        [ScoredPoint(id=position, version=0, score=0.0) for position in ranking]
        for ranking in rankings
        if ranking
    ]
    merged = reciprocal_rank_fusion(
        lists, limit=sum(len(ranking) for ranking in rankings), ranking_constant_k=CONST_RAG_RRF_K
    )
    return [int(point.id) for point in merged]


def _dense_order(
    text: str, haystacks: list[str], lexical: list[int], settings: Any, embedder: Any
) -> list[int]:
    """The BM25 order fused with the order of the cosine of each entry to the query. The vectors
    come from the embedding caches and are never stored with an entry. An embedder that fails
    leaves the BM25 order."""
    try:
        engine = embedder or _embedder(settings)
        query = engine.embed_query(text)
        vectors = engine.embed_texts(haystacks)
    except (DevOpsCLIError, OSError) as exc:
        logger.debug("The dense arm of the entries tier failed: %s", exc)
        return lexical
    nearest = sorted(
        range(len(vectors)),
        key=lambda index: cosine_similarity(vectors[index], query),
        reverse=True,
    )
    return fuse_rankings([lexical, nearest[:_DENSE_TOP]])


def _embedder(settings: Any) -> Any:
    """The embedder of the dense arm, with the limit of a brain read. It is kept, so its caches
    serve the next read."""
    global _EMBEDDER
    from devops_cli.ai.rag.embeddings import create_embedder
    from devops_cli.config.settings import get_ai_api_key

    limit = settings.embed_timeout_seconds
    with _EMBEDDER_LOCK:
        if _EMBEDDER is None or _EMBEDDER[0] != limit:
            st = load_settings()
            ai = st.ai.model_copy(deep=True)
            ai.timeout = limit
            ai.tasks.embedding.timeout = limit
            _EMBEDDER = (limit, create_embedder(ai, api_key=get_ai_api_key(st)))
        return _EMBEDDER[1]


def _words(hit: Mapping[str, Any]) -> set[str]:
    return set(tokenize(_haystack(hit)))


def _collapse(hits: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Join each hit that shares at least `DUPLICATE_JACCARD` of its words with a better hit into
    that hit, which names the ids of the hits that it took in."""
    kept: list[tuple[dict[str, Any], set[str]]] = []
    for hit in hits:
        words = _words(hit)
        for better, held in kept:
            union = words | held
            if union and len(words & held) / len(union) >= DUPLICATE_JACCARD:
                better.setdefault("duplicates", []).append(hit["id"])
                break
        else:
            kept.append((hit, words))
    return [hit for hit, _ in kept]


def _group_by_file(hits: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Join the hits that cite the same file (their first `path:` link) into the best of them,
    which names the ids of the hits that it took in. A hit with no `path:` link stays alone."""
    first: dict[str, dict[str, Any]] = {}
    kept: list[dict[str, Any]] = []
    for hit in hits:
        path = next((str(link) for link in hit["links"] if str(link).startswith("path:")), "")
        if path and path in first:
            first[path].setdefault("grouped", []).append(hit["id"])
            continue
        if path:
            first[path] = hit
        kept.append(hit)
    return kept


def hit_of(record: Mapping[str, Any], tier: str, scope: str) -> dict[str, Any]:
    """The hit form of an entry or of a pending proposal of `scope`."""
    pending = tier == TIER_PENDING
    body = str(record.get("body", ""))
    origin = str(record.get("origin_class", ""))
    identifier = record.get("id") if pending else record.get("identifier")
    return {
        "tier": tier,
        "scope": scope,
        "id": f"{'proposal' if pending else 'entry'}:{identifier}",
        "title": str(record.get("title", "")),
        "snippet": json.dumps(body[:_SNIPPET_CHARS]),
        "links": list(record.get("links") or ()),
        "kind": str(record.get("kind", "")),
        "decision": _decision(record),
        "visibility": str(record.get("visibility") or "private"),
        "validity": {
            **{
                name: record.get(name) or "" for name in ("valid_from", "valid_until", "invalid_at")
            },
            **({"review_by": record["review_by"]} if record.get("review_by") else {}),
        },
        "state": _PENDING if pending else str(record.get("state", "")),
        "review_state": str(record.get("review_state") or ("pending_review" if pending else "")),
        "origin_class": origin,
        "marks": list(record.get("marks") or ()),
        "body": f"```data origin={origin}\n{json.dumps(body)}\n```",
        **_note(record.get("provenance") or {}),
    }


def _note(provenance: Mapping[str, Any]) -> dict[str, Any]:
    """Where a note comes from (#11734); nothing for a record that names no repository."""
    if not provenance.get("repository"):
        return {}
    return {"note": {name: provenance.get(name, "") for name in _NOTE_NAMES}}


def _docs_line(record: Mapping[str, Any]) -> str:
    """The docs line that records a decision; empty for a value that the writer would refuse."""
    link = record.get("recorded_in")
    return str(link) if is_record_link(link) else ""


def _decision(record: Mapping[str, Any]) -> str:
    """The claim mark of a decision entry: it names the docs line that records it, or says that it
    may be replaced. An entry of another kind has no mark."""
    if record.get("kind") != "decision":
        return ""
    recorded = _docs_line(record)
    return (
        f"{CLAIM_MARK}; recorded in {recorded}" if recorded else f"{CLAIM_MARK}; possibly replaced"
    )


def _scopes(reader: Reader) -> list[str]:
    names = (reader.repo, OWNER_SCOPE, reader.private_scope)
    return list(dict.fromkeys(name.casefold() for name in names if name))


def _readable(entry: Mapping[str, Any]) -> bool:
    return entry.get("state") == _ACTIVE and entry.get("review_state") != _UNREADABLE_REVIEW


def _haystack(hit: Mapping[str, Any]) -> str:
    return f"{hit['title']}\n{json.loads(hit['snippet'])}"


def _pending_records(client: Any, scope: str, author: str) -> dict[str, dict[str, Any]]:
    """The pending proposals of `author` in `scope`, by proposal id. A damaged record is left out
    with no log line: each daily run names it (#11904)."""
    origin = GateOrigin.WORKSTATION
    fields = hash_fields(pending_key(origin, scope.casefold()), client=client)
    found = {name: read_field(name, raw, origin, scope) for name, raw in fields.items()}
    return {
        name: field.known()
        for name, field in found.items()
        if field.held is not None and field.held.author == author
    }


def _pending(client: Any, reader: Reader, scope: str) -> list[dict[str, Any]]:
    """The pending proposals of the client of `reader` in `scope`. A proposal holds no visibility
    yet, so a public session reads none of them."""
    if reader.repo_public and not _named(reader, scope):
        return []
    records = _pending_records(client, scope, reader.client)
    return [hit_of(record, TIER_PENDING, scope) for record in records.values()]


def _named(reader: Reader, scope: str) -> bool:
    return bool(reader.private_scope) and reader.private_scope.casefold() == scope.casefold()


def _object(raw: Any) -> dict[str, Any] | None:
    try:
        value = json.loads(raw.decode("utf-8", "replace") if isinstance(raw, bytes) else raw)
    except TypeError, ValueError:
        return None
    return value if isinstance(value, dict) else None


def _text(raw: Any) -> str:
    if raw is None:
        return ""
    return raw.decode("utf-8", "replace") if isinstance(raw, bytes) else str(raw)


def read_entry(
    entry_id: str, reader: Reader, *, client: Any = None, cache: EntriesCache | None = None
) -> dict[str, Any] | None:
    """The hit of `entry:<id>` or `proposal:<id>`, or None. An id that is unknown and an id that the
    reader may not read give the same None, and a proposal of another client is not readable.
    A store that does not answer raises `BrainStoreError`."""
    form, _, name = entry_id.partition(":")
    if form not in {"entry", "proposal"} or not name:
        return None
    connection = client or store_client()
    scopes = _scopes(reader)
    loaded = (cache or _CACHE).read(connection, scopes) if form == "entry" else {}
    for scope in scopes:
        rule = allowed_visibility(reader, scope)
        if rule is None:
            continue
        if form == "entry":
            entry = loaded[scope.casefold()].get(name)
            if (
                entry is not None
                and entry.get("review_state") != _UNREADABLE_REVIEW
                and rule.admits(entry)
            ):
                return hit_of(entry, TIER_ENTRIES, scope)
            continue
        if reader.repo_public and not _named(reader, scope):
            continue
        record = _pending_records(connection, scope, reader.client).get(name)
        if record is not None:
            return hit_of(record, TIER_PENDING, scope)
    return None


def list_entries(
    reader: Reader,
    *,
    scope: str = "",
    client_name: str = "",
    cursor: str = "",
    limit: int = 50,
    fields: Sequence[str] = LIST_DEFAULT_FIELDS,
    client: Any = None,
    cache: EntriesCache | None = None,
) -> dict[str, Any]:
    """A page of the durable entries that `reader` may read, sorted by scope and identifier.

    `scope` narrows the page to one scope and `client_name` to the entries of one client (`self` is
    the client of the reader). The cursor is the key of the last row of the page before. A page can
    hold fewer rows than `limit` and still name a next cursor: it ends before its rows pass
    `LIST_MAX_CHARS`. The field `record` is the whole entry as the store holds it. With
    `client_name` of `self`, the page also holds the deny records of the readable scopes, so a push
    knows which of its notes the brain refuses. A store that does not answer raises
    `BrainStoreError`."""
    wanted = client_name if client_name != SELF else reader.client
    connection = client or store_client()
    scopes = [name for name in _scopes(reader) if not scope or name == scope.casefold()]
    loaded = (cache or _CACHE).read(connection, scopes)
    rows: list[tuple[str, dict[str, Any]]] = []
    for name in scopes:
        rule = allowed_visibility(reader, name)
        if rule is None:
            continue
        for identifier, entry in loaded[name].items():
            provenance = entry.get("provenance") or {}
            if rule.admits(entry) and (not wanted or provenance.get("client") == wanted):
                rows.append((f"{name}|{identifier}", _row(entry, name, fields)))
    rows.sort(key=lambda item: item[0])
    rows = [item for item in rows if item[0] > cursor] if cursor else rows
    page = rows[: max(1, min(limit, LIST_MAX_LIMIT))]
    # Each row counts with the comma and the space after it. The first row always comes.
    sizes = accumulate(len(json.dumps(row)) + 2 for _, row in page)
    page = page[: max(1, sum(size <= LIST_MAX_CHARS for size in sizes))]
    value: dict[str, Any] = {
        "entries": [row for _, row in page],
        "next_cursor": page[-1][0] if len(rows) > len(page) else None,
    }
    if client_name == SELF:
        value["deny"] = _denies(connection, scopes, reader)
    return value


def own_ids(
    reader: Reader, *, client: Any = None, cache: EntriesCache | None = None
) -> dict[str, Any]:
    """The ids of each entry and each pending proposal of the client of `reader`, in the scopes of its
    repository, in one answer, with the deny records (#11735).

    A push of memory notes compares them with the notes of the workstation. `recorded` says whether a
    docs line records the entry (`yes` or `no`), and not which one. A row holds no title, no body
    and no link, so a session of a public repository gets the ids of its private entries too. An
    identifier that is not of the form of an entry id is a text of a caller, so it has no row. A
    store that does not answer raises `BrainStoreError`."""
    connection = client or store_client()
    scopes = _scopes(reader)
    loaded = (cache or _CACHE).read(connection, scopes)
    rows: list[dict[str, str]] = []
    for scope in scopes:
        for entry in loaded[scope].values():
            if (entry.get("provenance") or {}).get("client") == reader.client:
                rows.append(_id_row(entry, scope, str(entry.get("state", ""))))
        for record in _pending_records(connection, scope, reader.client).values():
            rows.append(_id_row(record, scope, _PENDING))
    rows.sort(key=lambda row: tuple(row.values()))
    found = {"ids": rows, "deny": _denies(connection, scopes, reader)}
    return {
        name: [row for row in listed if ID_RE.fullmatch(row["identifier"])]
        for name, listed in found.items()
    }


def _id_row(record: Mapping[str, Any], scope: str, state: str) -> dict[str, str]:
    provenance = record.get("provenance") or {}
    values = {
        "identifier": record.get("identifier"),
        "scope": scope,
        "rev": record.get("rev"),
        "state": state,
        "adapter": provenance.get("adapter"),
        "repository": provenance.get("repository"),
        "harness": provenance.get("harness"),
        "kind": record.get("kind"),
        "recorded": "yes" if _docs_line(record) else "no",
    }
    return {name: str(values[name] or "") for name in ID_FIELDS}


def digest_lines(
    reader: Reader, max_chars: int, *, client: Any = None, cache: EntriesCache | None = None
) -> list[str]:
    """The lines of the start digest of `reader.harness`: the entries of the client, durable or
    pending, whose provenance names another harness, by kind priority and then recency, cut
    between two lines at `max_chars`. The digest holds a pending proposal only when its op is
    `add` or `update`, and a pending feedback proposal gives no line. A line holds the id, the
    kind, the title and the start of the body, each as a JSON string, so no body can start a new
    line. A store that does not answer raises `BrainStoreError`."""
    if not 0 < max_chars <= DIGEST_MAX_CHARS:
        raise ValidationError(f"max_chars is at most {DIGEST_MAX_CHARS}", field="max_chars")
    digest = replace(reader, purpose=Purpose.START_DIGEST)
    connection = client or store_client()
    scopes = _scopes(digest)
    loaded = (cache or _CACHE).read(connection, scopes)
    found: list[tuple[dict[str, Any], str]] = []
    for scope in scopes:
        rule = allowed_visibility(digest, scope)
        if rule is None:
            continue
        for entry in loaded[scope.casefold()].values():
            if _readable(entry) and rule.admits(entry):
                hit = hit_of(entry, TIER_ENTRIES, scope)
                found.append((hit, str(entry.get("updated_at", ""))))
        for record in _pending_records(connection, scope, digest.client).values():
            if record.get("op") in CONTENT_OPS and rule.admits(record):
                hit = hit_of(record, TIER_PENDING, scope)
                found.append((hit, str(record.get("created_at", ""))))
    found.sort(key=lambda item: item[1], reverse=True)
    found.sort(key=lambda item: kind_rank(item[0]))
    lines: list[str] = []
    size = 0
    for hit, _ in found:
        line = _digest_line(hit)
        size += len(line) + (1 if lines else 0)
        if size > max_chars:
            break
        lines.append(line)
    return lines


def _plain(value: object) -> str:
    """A field of a digest line: itself when it is printable text with no space, else a JSON string,
    so no stored field can end the line or start another."""
    text = str(value)
    return (
        text
        if text.isprintable() and not any(char.isspace() for char in text)
        else json.dumps(text)
    )


def _digest_line(hit: Mapping[str, Any]) -> str:
    mark = f" ({hit['decision']})" if hit["decision"] else ""
    return (
        f"- {_plain(hit['id'])} [{_plain(hit['kind'])}] {json.dumps(hit['title'])}: "
        f"{hit['snippet']}{mark}"
    )


def kind_rank(record: Mapping[str, Any]) -> int:
    """The place of the kind of `record` in the order of a digest (`DIGEST_KIND_ORDER`)."""
    kind = record.get("kind")
    return DIGEST_KIND_ORDER.index(kind) if kind in DIGEST_KIND_ORDER else len(DIGEST_KIND_ORDER)


def _row(entry: Mapping[str, Any], scope: str, fields: Sequence[str]) -> dict[str, Any]:
    provenance = entry.get("provenance") or {}
    known = {
        **{name: entry.get(name, "") for name in LIST_FIELDS},
        "scope": scope,
        "client": provenance.get("client", ""),
        "harness": provenance.get("harness", ""),
        "record": dict(entry),
    }
    return {name: known[name] for name in fields}


def _denies(client: Any, scopes: Sequence[str], reader: Reader) -> list[dict[str, Any]]:
    """The deny records of the readable scopes, as rows of scope, identifier, reason and rev."""
    rows: list[dict[str, Any]] = []
    for scope in scopes:
        if allowed_visibility(reader, scope) is None:
            continue
        for identifier, raw in hash_fields(deny_key(scope.casefold()), client=client).items():
            record = _object(raw) or {}
            rows.append(
                {
                    "scope": scope,
                    "identifier": identifier,
                    "reason": record.get("reason", ""),
                    "rev": record.get("rev", ""),
                }
            )
    return sorted(rows, key=lambda row: (row["scope"], row["identifier"]))
