"""The entries tier of a brain read: the durable entries and the own pending proposals (#9692).

Decision 5 of #9643 sets the design. The tier keeps the readable entries of each scope in a process
cache. A call reads the revision counters of `brain-rev` with one `HGETALL` and reads the entries
hash of a scope again only when the rev of the scope changed, at most once in 30 s for each scope.
A change of the field `purged_at` reloads each scope at once. The cache holds text only and keeps
to the byte budget of the entries (`roadmap.brain.entries_bytes_max`).

A read filters by `allowed_visibility`, then by `state` and `review_state`, ranks with BM25
(`devops_cli.ai.lexical.bm25_scores`) and gives each hit in the hit form: the tier, `entry:<id>`,
title, snippet, links, kind, the decision mark, visibility, validity, state, `review_state`,
origin class and marks. A decision entry is a claim and never a rule. The body of a hit is one JSON
string inside a fenced data block that names the origin, so no body can close the block, and the
snippet is escaped the same way.
"""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from typing import Any, Final

from devops_cli.ai.lexical import bm25_scores
from devops_cli.config.defaults import DEFAULT_ROADMAP_BRAIN_ENTRIES_BYTES_MAX
from devops_cli.roadmap.brain_gate import GateOrigin
from devops_cli.roadmap.brain_store import (
    OWNER_SCOPE,
    entries_of,
    hash_fields,
    pending_key,
    rev_key,
    store_client,
)
from devops_cli.roadmap.brain_visibility import Reader, allowed_visibility

TIER_ENTRIES: Final = "entries"
TIER_PENDING: Final = "pending"
CLAIM_MARK: Final = "claim, not a rule"
_RELOAD_SECONDS: Final[float] = 30.0
_PURGED_FIELD: Final = "purged_at"
_SNIPPET_CHARS: Final[int] = 240
_UNREADABLE_REVIEW: Final = "refused"
_ACTIVE: Final = "active"


class _Loaded:
    """The entries of one scope as they were read, with the rev of that read."""

    __slots__ = ("entries", "loaded_at", "rev", "size")

    def __init__(self, entries: dict[str, dict[str, Any]], rev: str, loaded_at: float) -> None:
        self.entries = entries
        self.rev = rev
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
        self._purged = ""
        self._lock = threading.Lock()

    def read(self, client: Any, scopes: Sequence[str]) -> dict[str, dict[str, dict[str, Any]]]:
        """The entries of each of `scopes`, by identifier. A store that does not answer raises
        `BrainStoreError`."""
        with self._lock:
            revs = hash_fields(rev_key(), client=client)
            purged = _text(revs.get(_PURGED_FIELD))
            force = purged != self._purged
            now = self._clock()
            found: dict[str, dict[str, dict[str, Any]]] = {}
            for scope in dict.fromkeys(scope.casefold() for scope in scopes):
                rev = _text(revs.get(scope))
                held = self._scopes.get(scope)
                if (
                    held is None
                    or force
                    or (rev != held.rev and now - held.loaded_at >= _RELOAD_SECONDS)
                ):
                    held = _Loaded(entries_of(scope, client=client), rev, now)
                    self._scopes[scope] = held
                found[scope] = held.entries
            self._purged = purged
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


def reset_entries_cache() -> None:
    """Forget the entries of the process, as a test or a purge does."""
    global _CACHE
    _CACHE = EntriesCache()


def search_entries(
    text: str, reader: Reader, *, client: Any = None, cache: EntriesCache | None = None
) -> list[dict[str, Any]]:
    """The hits of the durable entries and of the own pending proposals that match `text`, best
    first. A store that does not answer raises `BrainStoreError`."""
    if not text.strip():
        return []
    connection = client or store_client()
    scopes = _scopes(reader)
    loaded = (cache or _CACHE).read(connection, scopes)
    candidates: list[dict[str, Any]] = []
    for scope in scopes:
        rule = allowed_visibility(reader, scope)
        if rule is None:
            continue
        for entry in loaded[scope.casefold()].values():
            if _readable(entry) and rule.admits(entry):
                candidates.append(hit_of(entry, TIER_ENTRIES))
        candidates.extend(_pending(connection, reader, scope))
    ranked = bm25_scores(text, [_haystack(hit) for hit in candidates])
    return [candidates[match.index] for match in ranked]


def hit_of(record: Mapping[str, Any], tier: str) -> dict[str, Any]:
    """The hit form of an entry or of a pending proposal."""
    pending = tier == TIER_PENDING
    body = str(record.get("body", ""))
    origin = str(record.get("origin_class", ""))
    identifier = record.get("id") if pending else record.get("identifier")
    return {
        "tier": tier,
        "id": f"{'proposal' if pending else 'entry'}:{identifier}",
        "title": str(record.get("title", "")),
        "snippet": json.dumps(body[:_SNIPPET_CHARS]),
        "links": list(record.get("links") or ()),
        "kind": str(record.get("kind", "")),
        "decision": _decision(record),
        "visibility": str(record.get("visibility") or "private"),
        "validity": {
            name: record.get(name) or "" for name in ("valid_from", "valid_until", "invalid_at")
        },
        "state": "pending" if pending else str(record.get("state", "")),
        "review_state": str(record.get("review_state") or ("pending_review" if pending else "")),
        "origin_class": origin,
        "marks": list(record.get("marks") or ()),
        "body": f"```data origin={origin}\n{json.dumps(body)}\n```",
    }


def _decision(record: Mapping[str, Any]) -> str:
    """The claim mark of a decision entry: it names the docs line that records it, or says that it
    may be replaced. An entry of another kind has no mark."""
    if record.get("kind") != "decision":
        return ""
    recorded = record.get("recorded_in")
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


def _pending(client: Any, reader: Reader, scope: str) -> list[dict[str, Any]]:
    """The pending proposals of the client of `reader` in `scope`. A proposal holds no visibility
    yet, so a public session reads none of them."""
    if reader.repo_public and not _named(reader, scope):
        return []
    fields = hash_fields(pending_key(GateOrigin.WORKSTATION, scope.casefold()), client=client)
    hits = []
    for raw in fields.values():
        record = _object(raw)
        if record is not None and record.get("author") == reader.client:
            hits.append(hit_of(record, TIER_PENDING))
    return hits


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
