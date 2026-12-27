"""The brain service: the ranked search of the project brain, the read of one entry, and the local
tier that answers while `valkey-roadmap` does not (#4671, ADR 0072 item 4).

The brain index of the alternatives results (`devops_cli.roadmap.brain_index`) holds one hash for
the check of each item of a repository. The CLI, the MCP domain and the job toolsets read it
through this module, so the rank, the fallback and the repository scope live in one place:

- **The scope.** `RepoRef` builds each key with the repository, so a search reads the items of one
  repository only: an entry of another repository never matches.
- **The rank.** `search_brain` reads each item entry whole, with the name and the URL of its tool
  and the URL of each of its references, and keeps the entries that name the text: an entry that
  names the text in its tool first, then one that names it in a reference URL, then one that names
  it in its verdict. The newest check comes first, then the lowest number. The text is compared
  as lowercase words, so `Token-budget` and `token budget` are the same text.
- **The order.** `search_brain` gives the digest facts first. It then sends the top docs passages,
  the top index entries, the top durable entries and the top archived decisions to the gateway
  cross-encoder in one call, and gives the first hits of that order as one list. With no rerank
  route, or when it fails, reciprocal rank fusion merges the lists.
- **The archived decisions.** The decisions tier (ADR 0072 item 7, #9698) reads the passages of the
  class `decision`: the Decisions and Rejected alternatives sections of the archived OpenSpec
  changes. A default search leaves them out. Each hit names its change folder and its section.
- **The durable entries.** The entries tier (`devops_cli.roadmap.brain_durable`) reads the durable
  entries of the repository and of the owner scope, and the pending proposals of the client of
  the reader, and ranks them with BM25. `devops_cli.roadmap.brain_visibility.allowed_visibility`
  decides what a reader may read: a session of a public repository reads public entries only,
  unless the call names a private scope. `show` reads `item:<n>`, `entry:<id>` and
  `proposal:<id>`, `list` pages the readable entries and `digest` gives the entries of the client
  from other harnesses. An unknown id and an unreadable id look the same.
- **The access.** A run reads the brain of a public repository and of its task repository (#9678).
  The brain endpoint serves the one workstation client and has no task repository, so it reads the
  brain of each repository of `service.repos` instead, also of a private one, and of no other
  (#11659). A process is the endpoint when it logs in to the store as the ACL user `brainmcp`. Each
  entry that this opens comes from the store over that login, so the name of the user alone opens
  nothing. The docs tier and the decisions tier read Qdrant and keep the rule of a RAG search in each
  process. Only the endpoint takes a private scope from a call, and it marks each index entry with
  its scope and its visibility.
- **The limits.** The digest, docs, index, entries and decisions tiers run in parallel under
  `roadmap.brain.server_budget_seconds`. The docs tier and the decisions tier share one embedding,
  and each one sends its own Qdrant query. Both hold the Qdrant and embedding limits of a brain read
  (`tier_timeout_seconds`, `embed_timeout_seconds`), so the socket stops a stalled call, and a tier
  that fails or stops is named in `unavailable` while the others answer. The two tiers are off when
  `ai.rag.enabled` is false or there is no `qdrant.url`. A tier that is off did not fail, so it is
  not named. The digest tier opens no socket and has no deadline.
- **The tiers.** A search reads the shared tier of `valkey-roadmap` (`roadmap_state_tier`). It
  keeps its last result in the local tier of the process, and while the store does not answer,
  that result answers, marked `local`. With no such result the search gives no entry and marks
  the brain index `unavailable`, so a reader tells a miss from an outage. A process that names no
  `roadmap.state.url` marks it `not configured`. A workstation reads the shared tier through the
  brain endpoint of `roadmap.brain.url` (`devops_cli.roadmap.brain_remote`, #9694).

**Fail soft.** Each read of the index gives None while the store does not answer, and no command
raises (ADR 0071 item 4).
"""

from __future__ import annotations

import json
import logging
import re
import threading
import time
from collections import OrderedDict
from collections.abc import Callable, Iterable
from concurrent.futures import wait
from dataclasses import dataclass, replace
from datetime import datetime
from itertools import pairwise
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

from devops_cli.ai.rag import scope as rag_scope
from devops_cli.citation import StructuredCitation, render_permalink, span_hash
from devops_cli.config.constants import (
    CONST_DOCS_CLASS_DECISION,
    CONST_DOCS_CLASS_GENERATED,
    CONST_DOCS_CLASS_HAND_WRITTEN,
    CONST_DOCS_CLASS_RECORD,
    CONST_EXIT_USAGE,
    CONST_RAG_DEFAULT_EXCLUDED_PREFIXES,
    CONST_ROADMAP_BRAIN_ENDPOINT_USER,
)
from devops_cli.core.process import run_subprocess
from devops_cli.core.repo import _repo_root_candidates, get_repo_origin_name
from devops_cli.docs.inventory import decision_section, document_class
from devops_cli.exceptions import DevOpsCLIError
from devops_cli.exceptions.ai import http_status_of_cause
from devops_cli.exceptions.roadmap import BrainStoreError
from devops_cli.exceptions.validation import ValidationError
from devops_cli.github.repo_ref import RepoRef
from devops_cli.roadmap import brain_durable
from devops_cli.roadmap.brain_gate import GateOrigin
from devops_cli.roadmap.brain_index import BrainIndex, HeldEntry, item_entry_id
from devops_cli.roadmap.brain_store import WORKSTATION_CLIENT, known_scopes
from devops_cli.roadmap.brain_visibility import Reader
from devops_cli.roadmap.stores.store import GitHubState, Verdict
from devops_cli.telemetry import ContextPropagatingThreadPoolExecutor
from devops_cli.valkey.cache import roadmap_state_tier

if TYPE_CHECKING:
    from devops_cli.ai.rag.models import CodeChunk
    from devops_cli.config.settings import Settings

logger = logging.getLogger(__name__)

# The tier that answered a search: the shared `valkey-roadmap`, the local tier of the process, and
# none, which marks the brain index unavailable or, with no `roadmap.state.url`, not configured.
_TIER_SHARED: Final[str] = "shared"
_TIER_LOCAL: Final[str] = "local"
_TIER_UNAVAILABLE: Final[str] = "unavailable"
_TIER_NOT_CONFIGURED: Final[str] = "not configured"
_SOURCE_DIGEST: Final[str] = "digest"
_SOURCE_DOCS: Final[str] = "docs"
_SOURCE_DECISIONS: Final[str] = "decisions"
_SOURCE_INDEX: Final[str] = "index"
_SOURCE_ENTRIES: Final[str] = "entries"
_SOURCE_CHECKOUT: Final[str] = "checkout"
_ALLOWED_DOC_CLASSES: Final[frozenset[str]] = frozenset(
    {
        CONST_DOCS_CLASS_GENERATED,
        CONST_DOCS_CLASS_HAND_WRITTEN,
        CONST_DOCS_CLASS_RECORD,
    }
)
# The most hits of each list that a search gives: digest, ranked docs and index, and checkout.
_MAX_HITS_PER_LIST: Final[int] = 10
# How many docs passages, and how many index entries, one search ranks together.
# The pool is larger than the list it gives, so that the cross-encoder chooses.
_RANKED_HITS_PER_SOURCE: Final[int] = 25
# How well an entry names the text of a search: its tool, a reference URL, and its verdict.
_SCORE_TOOL: Final[int] = 3
_SCORE_REFERENCE: Final[int] = 2
_SCORE_VERDICT: Final[int] = 1
# The most digits of the number of an item key. `int` refuses a text of more than 4,300 digits.
_NUMBER_MAX_DIGITS: Final[int] = 10
# How many results of a search the local tier of the process keeps, the oldest left out first.
_LOCAL_SEARCH_MAX_ENTRIES: Final[int] = 32
_WORD: Final[re.Pattern[str]] = re.compile(r"[a-z0-9]+")
_PRIVATE: Final[str] = "private"
_PUBLIC: Final[str] = "public"
_NO_PRIVATE_SCOPE: Final[str] = (
    "Only the brain endpoint gives the private entries of a named scope. Set roadmap.brain.url to the "
    "URL of the endpoint."
)

# The local tier of the process: the last result of each search of each repository.
_LOCAL_SEARCHES: OrderedDict[tuple[str, str], BrainSearch] = OrderedDict()
# The last project digest of the process, by its key. Only one, so a long process holds no old ones.
_DIGEST_CACHE: dict[str, Any] = {}
_LOCAL_LOCK = threading.Lock()


@dataclass(frozen=True)
class BrainRecord:
    """One brain entry as a reader takes it: an index check entry or a cited fact/passage."""

    number: int | None = None
    verdict: Verdict | None = None
    checked_at: datetime | None = None
    state: GitHubState | None = None
    tool_id: str = ""
    tool_name: str = ""
    tool_url: str = ""
    refs: tuple[str, ...] = ()
    uses: tuple[str, ...] = ()
    source: str = _SOURCE_INDEX
    text: str = ""
    citation: dict[str, Any] | None = None
    hit: dict[str, Any] | None = None
    # The scope and the visibility of an index entry, which the brain endpoint sets.
    mark: dict[str, str] | None = None
    # The change folder and the section of an archived decision. The citation has no field for them.
    place: dict[str, str] | None = None

    @property
    def sources(self) -> tuple[str, ...]:
        """Where the record comes from: tool/reference URLs for index or cited links otherwise."""
        if self.source != _SOURCE_INDEX:
            return tuple(dict.fromkeys(src for src in self.refs if src))
        return tuple(dict.fromkeys(url for url in (self.tool_url, *self.refs) if url))

    def value(self) -> dict[str, Any]:
        """The entry as the JSON of a command holds it."""
        if self.hit is not None:
            return {"source": self.source, **self.hit}
        if self.source != _SOURCE_INDEX:
            return {
                "source": self.source,
                "text": self.text,
                "citation": self.citation,
                "sources": list(self.sources),
                **(self.place or {}),
            }
        return {
            "source": self.source,
            "number": self.number,
            "verdict": self.verdict.value if self.verdict is not None else "",
            "checked_at": self.checked_at.isoformat() if self.checked_at is not None else "",
            "state": self.state.value if self.state is not None else "",
            "tool": {"id": self.tool_id, "name": self.tool_name, "url": self.tool_url},
            "sources": list(self.sources),
            "uses": list(self.uses),
            **(self.mark or {}),
        }


@dataclass(frozen=True)
class BrainSearch:
    """What a search gave: the entries in rank order, and the tier that answered, which is
    `shared`, `local`, `unavailable` or `not configured`."""

    records: tuple[BrainRecord, ...] = ()
    tier: str = _TIER_UNAVAILABLE
    unavailable: tuple[str, ...] = ()

    def value(self) -> dict[str, Any]:
        """The search as the JSON of a command holds it. The key `unavailable` names the tiers
        that failed or stopped at their limit, and shows only when one did."""
        value: dict[str, Any] = {
            "records": [record.value() for record in self.records],
            "tier": self.tier,
        }
        if self.unavailable:
            value["unavailable"] = list(self.unavailable)
        return value


def _normalized(text: str) -> str:
    """`text` in lowercase words joined by one space, so that `Token-budget` and `token budget`
    are the same text."""
    return " ".join(_WORD.findall(text.lower()))


def _number(word: str) -> int | None:
    """The number that `word` gives: ASCII digits, at most `_NUMBER_MAX_DIGITS` of them; None for
    any other text. A person can change a key or a field of the index, so no value makes the read
    raise."""
    if word.isascii() and word.isdecimal() and len(word) <= _NUMBER_MAX_DIGITS:
        return int(word)
    return None


def _key_number(key: str) -> int | None:
    """The number of the item of an item key, such as `roadmap:v1:brain-item:acme/widgets:7`; None
    for any other text."""
    return _number(key.rpartition(":")[2])


def _item_number(entry_id: str) -> int | None:
    """The number of the item of an entry id, such as `item:7`; None for an id of another kind and
    for a text that is no id of an item."""
    _, _, word = entry_id.partition(":")
    number = _number(word)
    return number if number is not None and entry_id == item_entry_id(number) else None


def _record(held: HeldEntry, mark: dict[str, str] | None) -> BrainRecord:
    """The record that the entry `held` gives, with the `mark` of its repository."""
    return BrainRecord(
        number=held.number,
        verdict=held.verdict,
        checked_at=held.checked_at,
        state=held.state,
        tool_id=held.tool_id,
        tool_name=held.tool_name,
        tool_url=held.tool_url,
        refs=held.refs,
        uses=held.uses,
        mark=mark,
    )


def _score(text: str, record: BrainRecord) -> int:
    """How well `record` names the text `text`, which `_normalized` gave: its tool first, then a
    reference URL, then its verdict, and 0 for an entry that names none of them."""
    if not text:
        return 0
    for score, values in (
        (_SCORE_TOOL, (record.tool_id, record.tool_name, record.tool_url)),
        (_SCORE_REFERENCE, record.refs),
        (_SCORE_VERDICT, (record.verdict.value if record.verdict is not None else "",)),
    ):
        if text in _normalized(" ".join(values)):
            return score
    return 0


def _ranked(text: str, records: Iterable[BrainRecord]) -> list[BrainRecord]:
    """The records that name `text`, in rank order: an entry that names the tool first, then one
    that names a reference URL, then its verdict, the newest check first, then the lowest number.
    An entry that names none of them is left out."""
    query = _normalized(text)
    scored = [(score, record) for record in records if (score := _score(query, record)) > 0]
    scored.sort(
        key=lambda pair: (
            -pair[0],
            -(pair[1].checked_at.timestamp() if pair[1].checked_at is not None else 0.0),
            pair[1].number or 0,
        )
    )
    return [record for _, record in scored]


def brain_index_for(repo: str) -> BrainIndex | None:
    """The brain index of `repo` over the tier of `valkey-roadmap`; None when the process names no
    `roadmap.state.url`."""
    tier = roadmap_state_tier()
    return None if tier is None else BrainIndex(tier, RepoRef(repo))


def _is_endpoint() -> bool:
    """Whether this process is the brain endpoint: it logs in to the store as `brainmcp`. No argument
    and no header of a call sets this name. A process that sets it with no right to it gets no
    answer of the store, and each caller of this function opens entries of the store only."""
    from devops_cli.config.settings import load_settings

    return load_settings().roadmap.state.username == CONST_ROADMAP_BRAIN_ENDPOINT_USER


def _can_read_shared_index(repo: str) -> bool:
    """Whether the current run may read the shared brain of `repo` (#9678).

    The brain endpoint reads each repository of `service.repos` and no other (#11659). Each other
    process uses the access rule of the RAG chunk scope (`ai.rag.scope.can_read_repository`) and
    fails closed when the lookup fails or returns no affirmative value.
    """
    if _is_endpoint():
        return repo.casefold() in known_scopes()
    try:
        return bool(rag_scope.can_read_repository(repo))
    except (DevOpsCLIError, OSError, RuntimeError, ValueError) as exc:
        logger.debug("Shared brain index access check failed closed for %s: %s", repo, exc)
        return False


def _index_mark(repo: str) -> dict[str, str] | None:
    """The scope and the visibility that the brain endpoint puts on an index entry of `repo`, so the
    client knows which one is private. An unknown visibility counts as private. Another process
    reads the index of a repository that its run may read, and marks nothing."""
    if not _is_endpoint():
        return None
    public = rag_scope.repository_visibility(repo) == _PUBLIC
    return {"scope": repo.casefold(), "visibility": _PUBLIC if public else _PRIVATE}


def _shared_records(repo: str) -> tuple[BrainRecord, ...] | None:
    """The entry of each item of `repo` that the brain index holds, whole; None when the repository
    is outside the run's access scope, when the process has no tier of `valkey-roadmap`, or while
    the store does not answer."""
    if not _can_read_shared_index(repo):
        return None
    index = brain_index_for(repo)
    keys = None if index is None else index.item_keys()
    if index is None or keys is None:
        return None
    mark = _index_mark(repo)
    found: list[BrainRecord] = []
    try:
        for key in keys:
            number = _key_number(key)
            held = None if number is None else index.held_entry(number)
            if held is not None:
                found.append(_record(held, mark))
    except BrainStoreError as exc:
        logger.debug("The brain index stopped inside a read: %s", exc)
        return None
    return tuple(found)


def _remember(key: tuple[str, str], found: BrainSearch) -> None:
    """Keep `found` as the last result of the search of `key` in the local tier of the process, and
    leave the oldest result out above `_LOCAL_SEARCH_MAX_ENTRIES`."""
    with _LOCAL_LOCK:
        _LOCAL_SEARCHES[key] = found
        _LOCAL_SEARCHES.move_to_end(key)
        while len(_LOCAL_SEARCHES) > _LOCAL_SEARCH_MAX_ENTRIES:
            _LOCAL_SEARCHES.popitem(last=False)


def _local_search(key: tuple[str, str]) -> BrainSearch:
    """The last result of the search of `key` in the local tier of the process, marked `local`;
    no entry and the mark `unavailable` when the tier holds no result."""
    with _LOCAL_LOCK:
        cached = _LOCAL_SEARCHES.get(key)
        if cached is None:
            return BrainSearch()
        _LOCAL_SEARCHES.move_to_end(key)
        return BrainSearch(cached.records, _TIER_LOCAL)


def _checkout_root(repo: str) -> Path | None:
    """Return the local git root when the working directory sits in a checkout of `repo`."""
    want = repo.casefold()
    for candidate in _repo_root_candidates(Path.cwd()):
        if not (candidate / ".git").exists():
            continue
        origin = get_repo_origin_name(candidate)
        if origin and origin.casefold() == want:
            return candidate
    return None


def _cached_digest(root: Path, commit: str) -> Any:
    """The project digest of the checkout: the one of this process, then the one that an earlier
    process kept, then a new one, which takes some seconds. A checkout that changes during the
    build gives a digest of two states, so that one is not kept."""
    from devops_cli.ai import project_digest

    key = project_digest.digest_key(root, commit)
    if key is None:
        return project_digest.build_project_digest(root, commit)
    cached = _DIGEST_CACHE.get(key) or project_digest.kept_digest(key)
    if cached is None:
        cached = project_digest.build_project_digest(root, commit)
        if project_digest.digest_key(root, project_digest.head_commit(root)) != key:
            return cached
        project_digest.keep_digest(key, cached)
    _DIGEST_CACHE.clear()
    _DIGEST_CACHE[key] = cached
    return cached


def _digest_record(repo: str, commit: str, path: str, text: str) -> BrainRecord:
    citation = {"path": path, "commit": commit, "source": _SOURCE_DIGEST}
    ref = f"{path}@{commit}"
    return BrainRecord(source=_SOURCE_DIGEST, text=text, citation=citation, refs=(ref,))


def _setting_field_info(query: str) -> Any:
    """Resolve `query` to a dotted `Settings` field definition, or None when absent."""
    from devops_cli.config.settings import _key_field

    try:
        return _key_field(query)
    except KeyError, AttributeError:
        return None


def _match_digest_settings(query: str, digest: Any, repo: str, commit: str) -> list[BrainRecord]:
    records: list[BrainRecord] = []
    seen: set[str] = set()
    for entries in digest.settings.values():
        for entry in entries:
            name = str(entry.get("name", ""))
            lowered = name.lower()
            if not name:
                continue
            if lowered == query or (len(query) >= 4 and query in lowered):
                summary = (
                    f"Setting `{name}` ({entry.get('annotation', '')}, "
                    f"default={entry.get('default')})"
                )
                seen.add(lowered)
                records.append(
                    _digest_record(repo, commit, "src/devops_cli/config/settings.py", summary)
                )
            elif query.startswith(f"{lowered}.") and query not in seen:
                field_info = _setting_field_info(query)
                if field_info is None:
                    continue
                seen.add(query)
                summary = (
                    f"Setting `{query}` ({field_info.annotation}, default={field_info.default})"
                )
                records.append(
                    _digest_record(repo, commit, "src/devops_cli/config/settings.py", summary)
                )
    return records


def _match_digest_commands_pins_adrs(
    query: str, digest: Any, repo: str, commit: str
) -> list[BrainRecord]:
    records: list[BrainRecord] = []
    cmd_query = query.removeprefix("devops ").strip()
    if len(cmd_query) >= 4:
        for cmd in digest.commands:
            full = f"{cmd.get('group', '')} {cmd.get('command', '')}".strip().lower()
            if cmd_query == full or cmd_query in full:
                summary = f"Command `devops {full}`: {cmd.get('help', '')}".strip()
                group = str(cmd.get("group", "")).split()[0] or "main"
                path = f"src/devops_cli/commands/{group}.py"
                records.append(_digest_record(repo, commit, path, summary))
    for pin in digest.pins:
        name = str(pin.get("name", ""))
        if name and (name.lower() == query or (len(query) >= 4 and query in name.lower())):
            summary = f"Pinned `{name}` ({pin.get('version', '')})"
            records.append(_digest_record(repo, commit, str(pin.get("file", "")), summary))
    for adr in digest.decisions:
        path = str(adr.get("path", ""))
        title = str(adr.get("title", ""))
        if query in path.lower() or (len(query) >= 4 and query in title.lower()):
            summary = f"ADR `{title}` ({adr.get('status', '')})"
            records.append(_digest_record(repo, commit, path, summary))
    return records


def _digest_records(text: str, repo: str, root: Path | None) -> tuple[BrainRecord, ...]:
    """Match commands, settings, pins, or ADRs in the project digest of this checkout."""
    query = text.strip().lower()
    if not query or root is None or not (root / "src" / "devops_cli").is_dir():
        return ()
    from devops_cli.ai.project_digest import head_commit

    commit = head_commit(root)
    if not commit:
        return ()
    digest = _cached_digest(root, commit)
    hits = [
        *_match_digest_settings(query, digest, repo, commit),
        *_match_digest_commands_pins_adrs(query, digest, repo, commit),
    ]
    return tuple(hits[:_MAX_HITS_PER_LIST])


def _is_allowed_path(path: str) -> bool:
    """Whether a path is no path that the index leaves out by default."""
    return bool(path) and not path.startswith(CONST_RAG_DEFAULT_EXCLUDED_PREFIXES)


def _is_allowed_doc(path: str, doc_class: str) -> bool:
    return _is_allowed_path(path) and doc_class in _ALLOWED_DOC_CLASSES


_BOUNDED: tuple[tuple[Any, ...], Any] | None = None
_BOUNDED_LOCK = threading.Lock()


def _has_docs_tier(settings: Settings) -> bool:
    """Whether the docs tier and the decisions tier are on: `ai.rag.enabled` is true and `qdrant.url`
    is set. A tier that is off has no answer and is no failure (#11847)."""
    return settings.ai.rag.enabled and bool(settings.qdrant.url)


def _warn_of_failure(cause: str, tiers: str = "docs and decisions tiers") -> None:
    logger.warning("The %s of the project brain failed: %s", tiers, cause)


def _cause_of(exc: Exception) -> str:
    """The type of `exc` and the HTTP status of the reply, or the type of the error below it. Its
    text stays out of the log: it can hold the text of the query, which can be private."""
    below = exc.__cause__
    status = http_status_of_cause(exc) or (below and http_status_of_cause(below))
    detail = f"HTTP {status}" if status else type(below).__name__ if below else ""
    return f"{type(exc).__name__} ({detail})" if detail else type(exc).__name__


def _open_retriever() -> Any | None:
    """The retriever of the docs tier and the decisions tier; None when they are off
    (`_has_docs_tier`) or the store does not answer, which logs one warning. Its Qdrant client and
    its embedder carry the limits of a brain read (`roadmap.brain.tier_timeout_seconds` and
    `embed_timeout_seconds`), so the socket stops the call: an outer deadline cannot stop a worker
    thread. The retriever that other callers share keeps the settings of the process."""
    global _BOUNDED
    try:
        from devops_cli.ai.rag.indexer import resolve_rag_components
        from devops_cli.ai.rag.retriever import SemanticRetriever
        from devops_cli.config.settings import load_settings

        st = load_settings()
        if not _has_docs_tier(st):
            return None
        limits = (
            st.qdrant.url,
            st.roadmap.brain.tier_timeout_seconds,
            st.roadmap.brain.embed_timeout_seconds,
        )
        with _BOUNDED_LOCK:
            if _BOUNDED is not None and _BOUNDED[0] == limits:
                return _BOUNDED[1]
            bounded = st.model_copy(deep=True)
            bounded.qdrant.timeout = limits[1]
            bounded.ai.timeout = limits[2]
            bounded.ai.tasks.embedding.timeout = limits[2]
            components = resolve_rag_components(bounded)
            if not components.qdrant.is_alive():
                _warn_of_failure("Qdrant does not answer")
                return None
            retriever = SemanticRetriever(
                qdrant=components.qdrant,
                embedder=components.embedder,
                collection=components.collection,
                default_top_k=st.ai.rag.top_k,
            )
            _BOUNDED = (limits, retriever)
            return retriever
    except (DevOpsCLIError, OSError) as exc:
        _warn_of_failure(_cause_of(exc))
        return None


@dataclass(frozen=True)
class _SharedQuery:
    """What the docs tier and the decisions tier share in one search: the retriever, and the vector
    of the text. A part that failed, or that the settings turn off, is None."""

    retriever: Any | None = None
    vector: list[float] | None = None


def _share_query(text: str, retriever: Any | None) -> _SharedQuery:
    """Open the retriever and embed the text one time for both tiers, so a refused embedding is one
    request and one warning."""
    if not text.strip():
        return _SharedQuery(retriever)
    opened = _open_retriever() if retriever is None else retriever
    if opened is None:
        return _SharedQuery()
    try:
        return _SharedQuery(opened, opened.embed(text))
    except (DevOpsCLIError, OSError) as exc:
        _warn_of_failure(_cause_of(exc))
        return _SharedQuery(opened)


def _passages(
    tier: str, text: str, repo: str, shared: _SharedQuery, **narrowed: Any
) -> tuple[list[CodeChunk], bool]:
    """One search of the RAG collection for `tier`; return `(chunks, answered)`.

    Qdrant decides the visibility, the document class and the excluded points, so the search
    returns the allowed hits only. The repository narrows the search to its project. It is no
    task repository: `repo` comes from the `--repo` option and the `brain_search` tool, which a
    model sets, so the task repository is the one of the run (`ai.rag.scope`). The hits come in
    the fused order, because `search_brain` ranks them with the index entries. No retriever, no
    vector, a failed search, or a store with no index, gives `answered = False`. A search that fails
    logs one warning with its cause.
    """
    if not text.strip():
        return [], True
    if shared.retriever is None or shared.vector is None:
        return [], False
    try:
        found = shared.retriever.without_reranker().search(
            text, query_vector=shared.vector, project=repo, category="docs", **narrowed
        )
    except (DevOpsCLIError, OSError) as exc:
        _warn_of_failure(_cause_of(exc), f"{tier} tier")
        return [], False
    return [item.chunk for item in found], True


def _passage_record(
    source: str, repo: str, chunk: CodeChunk, place: dict[str, str] | None = None
) -> BrainRecord:
    """The record of one passage with its citation."""
    commit = chunk.commit or ""
    lines = (chunk.start_line, chunk.end_line)
    cit = StructuredCitation(
        path=chunk.file_path,
        commit=commit,
        lines=lines,
        span_hash=(chunk.content_hash or span_hash(chunk.content))[:16],
        doc_class=chunk.doc_class or document_class(chunk.file_path),
        generated_from=chunk.generated_from,
        adr_status=chunk.adr_status,
    )
    link = render_permalink(repo, commit, cit.path, lines) if commit else cit.path
    citation: dict[str, Any] = {
        "path": cit.path,
        "lines": [lines[0], lines[1]],
        "commit": cit.commit,
        "doc_class": cit.doc_class,
        "permalink": link,
    }
    return BrainRecord(
        source=source, text=chunk.content, citation=citation, refs=(link,), place=place
    )


def _docs_records(
    text: str, repo: str, shared: _SharedQuery
) -> tuple[tuple[BrainRecord, ...], bool]:
    """The passages of the documents that the index does not leave out, and whether the docs tier
    answered."""
    chunks, answered = _passages(
        _SOURCE_DOCS,
        text,
        repo,
        shared,
        doc_classes=sorted(_ALLOWED_DOC_CLASSES),
        top_k=_RANKED_HITS_PER_SOURCE,
    )
    allowed = (chunk for chunk in chunks if _is_allowed_path(chunk.file_path))
    return tuple(_passage_record(_SOURCE_DOCS, repo, chunk) for chunk in allowed), answered


def _decision_records(
    text: str, repo: str, shared: _SharedQuery, count: int
) -> tuple[tuple[BrainRecord, ...], bool]:
    """At most `count` decisions and rejected alternatives of the archived OpenSpec changes, each with
    its change folder and its section, and whether the decisions tier answered (ADR 0072 item 7).
    The index leaves the archive out of a default search, so this search asks for it."""
    chunks, answered = _passages(
        _SOURCE_DECISIONS,
        text,
        repo,
        shared,
        doc_classes=[CONST_DOCS_CLASS_DECISION],
        include_excluded=True,
        top_k=count,
    )
    records = []
    for chunk in chunks:
        section = " > ".join(decision_section(chunk.file_path, chunk.section_path))
        place = {"folder": Path(chunk.file_path).parent.name, "section": section}
        records.append(_passage_record(_SOURCE_DECISIONS, repo, chunk, place))
    return tuple(records), answered


def _checkout_records(text: str, repo: str, root: Path | None) -> tuple[BrainRecord, ...]:
    """Fallback `git grep` search over tracked Markdown in the matching git checkout."""
    if root is None or not text.strip() or "\x00" in text:
        return ()
    from devops_cli.ai.project_digest import head_commit

    commit = head_commit(root)
    if not commit:
        return ()
    res = run_subprocess(
        ["git", "-C", str(root), "grep", "-n", "-I", "-i", "-F", "-e", text, "HEAD", "--", "*.md"],
        env={"GIT_TERMINAL_PROMPT": "0"},
        check=False,
        local_read=True,
    )
    if res.returncode != 0 or not res.stdout:
        return ()
    records: list[BrainRecord] = []
    for raw_line in res.stdout.splitlines():
        rel_and_rest = raw_line.removeprefix("HEAD:")
        parts = rel_and_rest.split(":", 2)
        if len(parts) != 3 or not parts[1].isdigit():
            continue
        path, line_str, snippet = parts
        doc_class = document_class(path)
        if not _is_allowed_doc(path, doc_class):
            continue
        line_num = int(line_str)
        link = render_permalink(repo, commit, path, (line_num, line_num))
        ref = f"{path}:{line_num}"
        citation = {
            "path": path,
            "line": line_num,
            "lines": [line_num, line_num],
            "commit": commit,
            "doc_class": doc_class,
            "ref": ref,
            "permalink": link,
        }
        records.append(
            BrainRecord(
                source=_SOURCE_CHECKOUT,
                text=snippet.strip(),
                citation=citation,
                refs=(ref, link),
            )
        )
        if len(records) >= _MAX_HITS_PER_LIST:
            break
    return tuple(records)


def _index_search(text: str, repo: str) -> BrainSearch:
    """Search `valkey-roadmap` index or process-local fallback, updating local cache on hit."""
    if roadmap_state_tier() is None:
        return BrainSearch(tier=_TIER_NOT_CONFIGURED)
    key = (repo, _normalized(text))
    records = _shared_records(repo)
    if records is None:
        return _local_search(key)
    found = BrainSearch(tuple(_ranked(text, records)), _TIER_SHARED)
    _remember(key, found)
    return found


def _rerank_text(record: BrainRecord) -> str:
    """What the cross-encoder reads of `record`: the passage of a docs or decisions hit; the tool,
    the verdict, the references and the uses of an index entry, which holds no text."""
    if record.source != _SOURCE_INDEX:
        return record.text
    verdict = record.verdict.value if record.verdict is not None else ""
    words = (record.tool_name, record.tool_id, record.tool_url, verdict, *record.refs, *record.uses)
    return " ".join(word for word in words if word)


def _fused(*lists: tuple[BrainRecord, ...]) -> tuple[BrainRecord, ...]:
    """The reciprocal rank fusion of the ranked lists, a hit of an earlier list first on a tie."""
    pool = tuple(record for ranked in lists for record in ranked)
    cuts = [0]
    for ranked in lists:
        cuts.append(cuts[-1] + len(ranked))
    order = brain_durable.fuse_rankings([range(start, end) for start, end in pairwise(cuts)])
    return tuple(pool[position] for position in order)


def _one_ranking(
    text: str, retriever: Any | None, *lists: tuple[BrainRecord, ...]
) -> tuple[BrainRecord, ...]:
    """The hits of the ranked `lists` as one list: in the order of one call to the rerank route of
    `retriever`, and by reciprocal rank fusion with no route or when the call fails."""
    pool = tuple(record for ranked in lists for record in ranked)
    reranker = None if retriever is None else retriever.reranker
    if reranker is not None and pool:
        from devops_cli.ai.rag.retriever import observe_rerank

        start = time.perf_counter()
        ranked = reranker.rank(text, [_rerank_text(record) for record in pool], top_k=len(pool))
        observe_rerank(start, "fallback" if ranked is None else "ok")
        if ranked is not None:
            return tuple(pool[position] for position, _ in ranked)
    return _fused(*lists)


def _default_reader(repo: str, private_scope: str = "") -> Reader:
    """The reader of a workstation search of `repo`. A repository whose visibility is unknown counts
    as public, so a lookup that fails hides the private entries and never shows them. A private
    scope outside `service.repos` and the owner scope opens nothing."""
    visibility = rag_scope.repository_visibility(repo)
    return Reader(
        GateOrigin.WORKSTATION,
        WORKSTATION_CLIENT,
        repo,
        repo_public=visibility != _PRIVATE,
        private_scope=private_scope if private_scope.casefold() in known_scopes() else "",
    )


def _check_private_scope(private_scope: str) -> None:
    """Refuse a private scope of a call in each process but the brain endpoint: a job reads the
    entries of its own repository only (#9678)."""
    if private_scope and not _is_endpoint():
        raise ValidationError(_NO_PRIVATE_SCOPE, field="private_scope")


def _entry_record(hit: dict[str, Any]) -> BrainRecord:
    text = f"{json.dumps(hit['title'])} {hit['snippet']}"
    return BrainRecord(
        source=_SOURCE_ENTRIES,
        text=text,
        refs=tuple(str(link) for link in hit["links"]),
        hit=hit,
    )


def _entries_records(
    text: str, repo: str, reader: Reader | None, private_scope: str
) -> tuple[tuple[BrainRecord, ...], bool]:
    """The durable entries and the own pending proposals that match `text`, ranked by BM25, and
    whether the tier answered. A store that is not configured gives none and counts as answered,
    and a store that fails gives none and does not: the other tiers go on in both cases."""
    if not text.strip() or roadmap_state_tier() is None or not _can_read_shared_index(repo):
        return (), True
    try:
        hits = brain_durable.search_entries(text, reader or _default_reader(repo, private_scope))
    except (BrainStoreError, DevOpsCLIError, OSError) as exc:
        logger.debug("The entries tier of the project brain failed: %s", exc)
        return (), False
    return tuple(_entry_record(hit) for hit in hits[:_RANKED_HITS_PER_SOURCE]), True


def _run_tiers(
    calls: dict[str, Callable[[], Any]], budget: float, *, local: frozenset[str] = frozenset()
) -> dict[str, Any]:
    """Run the tiers in parallel under one deadline. A tier that is not done at the deadline is left
    out: its worker stops at the limit of its client, because a thread cannot be
    stopped from outside. A `local` tier opens no socket, so it has no deadline: its cold build
    can take longer than the budget, and it runs beside the other tiers. The pool gives each worker
    a copy of the context, so it reads the repository of the run."""
    pool = ContextPropagatingThreadPoolExecutor(
        max_workers=len(calls), thread_name_prefix="brain-tier"
    )
    futures = {name: pool.submit(call) for name, call in calls.items()}
    remote = [future for name, future in futures.items() if name not in local]
    done, _ = wait(remote, timeout=budget)
    results = {
        name: future.result() for name, future in futures.items() if name in local or future in done
    }
    pool.shutdown(wait=False, cancel_futures=True)
    return results


def search_brain(
    text: str,
    repo: str,
    *,
    private_scope: str = "",
    retriever: Any | None = None,
    reader: Reader | None = None,
) -> BrainSearch:
    """The digest facts, then the RAG docs, the brain index, the durable entries and the archived
    decisions as one ranked list (#10244, #9692, #9698), then the git checkout fallback (#8888).
    `reader` says who reads: it defaults to the workstation client of the session repository, which
    also reads the private entries of `private_scope`. The digest, docs, index, entries and decisions
    tiers run in parallel under `roadmap.brain.server_budget_seconds`. The docs tier and the
    decisions tier wait for one embedding. A tier that fails or stops at its limit is named in
    `unavailable`, and the call goes on. The checkout answers for a docs tier that failed and for one
    that is off, and only the first is named (#11847)."""
    from devops_cli.config.settings import load_settings

    _check_private_scope(private_scope)
    settings = load_settings()
    root = _checkout_root(repo)
    key = (repo, _normalized(text))
    docs_on = retriever is not None or _has_docs_tier(settings)
    pool = ContextPropagatingThreadPoolExecutor(max_workers=1, thread_name_prefix="brain-query")
    query = pool.submit(_share_query, text, retriever)
    pool.shutdown(wait=False)
    tiers = _run_tiers(
        {
            "digest": lambda: _digest_records(text, repo, root),
            "docs": lambda: _docs_records(text, repo, query.result()),
            "decisions": lambda: _decision_records(
                text, repo, query.result(), settings.roadmap.brain.decision_k
            ),
            "index": lambda: _index_search(text, repo),
            "entries": lambda: _entries_records(text, repo, reader, private_scope),
        },
        settings.roadmap.brain.server_budget_seconds,
        local=frozenset({"digest"}),
    )
    digest_recs = tiers.get("digest", ())
    docs_recs, docs_ok = tiers.get("docs", ((), False))
    decision_recs, decisions_ok = tiers.get("decisions", ((), False))
    index_found = tiers["index"] if "index" in tiers else _local_search(key)
    entries_recs, entries_ok = tiers.get("entries", ((), False))
    checkout_recs = () if docs_ok else _checkout_records(text, repo, root)
    ranked = _one_ranking(
        text,
        query.result().retriever if query.done() else retriever,
        docs_recs,
        index_found.records[:_RANKED_HITS_PER_SOURCE],
        entries_recs,
        decision_recs,
    )
    answered = {
        "docs": docs_ok or not docs_on,
        "decisions": decisions_ok or not docs_on,
        "index": "index" in tiers,
        "entries": entries_ok,
    }
    return BrainSearch(
        (*digest_recs, *ranked[:_MAX_HITS_PER_LIST], *checkout_recs),
        index_found.tier,
        tuple(name for name, ok in answered.items() if not ok),
    )


def read_brain_entry(
    entry_id: str, repo: str, *, private_scope: str = "", reader: Reader | None = None
) -> BrainRecord | None:
    """The entry of `entry_id` in `repo`, with its sources. The id is `item:<n>` for an index entry,
    `entry:<id>` for a durable entry and `proposal:<id>` for a pending proposal of the client of
    the reader, which also reads the private entries of `private_scope`. None when `repo` is outside
    the run's access scope, for an id of another kind, for an item that the index holds no entry
    for, and for an entry that the reader may not read: an unknown id and an unreadable id look the
    same. A store that does not answer raises `BrainStoreError`, because nobody knows then whether
    it holds the entry (#11802)."""
    _check_private_scope(private_scope)
    if not _can_read_shared_index(repo):
        return None
    if entry_id.partition(":")[0] in {"entry", "proposal"}:
        hit = brain_durable.read_entry(entry_id, reader or _default_reader(repo, private_scope))
        return None if hit is None else _entry_record(hit)
    number = _item_number(entry_id)
    if number is None:
        return None
    index = brain_index_for(repo)
    held = None if index is None else index.held_entry(number)
    return None if held is None else _record(held, _index_mark(repo))


def list_brain_entries(
    repo: str,
    *,
    scope: str = "",
    client_name: str = "",
    cursor: str = "",
    limit: int = 50,
    fields: tuple[str, ...] = brain_durable.LIST_DEFAULT_FIELDS,
    reader: Reader | None = None,
) -> dict[str, Any]:
    """A page of the durable entries that the reader of `repo` may read (`brain list`). A store that
    does not answer raises `BrainStoreError`. A repository outside the access scope gives an empty
    page."""
    if not _can_read_shared_index(repo):
        return {"entries": [], "next_cursor": None}
    return brain_durable.list_entries(
        reader or _default_reader(repo),
        scope=scope,
        client_name=client_name,
        cursor=cursor,
        limit=limit,
        fields=fields,
    )


def own_brain_ids(repo: str, *, reader: Reader | None = None) -> dict[str, Any]:
    """The ids of the entries and the pending proposals of the client of the reader of `repo`
    (`brain list --own-ids`). A repository outside the access scope is an error and no empty list,
    because the caller takes a missing id for a note that the brain does not hold. The exit code is
    the one of a wrong argument, so the endpoint counts no outage (#11833)."""
    if not _can_read_shared_index(repo):
        text = f"The brain does not serve the repository {repo}."
        raise ValidationError(text, field="repo", exit_code=CONST_EXIT_USAGE)
    return brain_durable.own_ids(reader or _default_reader(repo))


def brain_digest(
    repo: str,
    harness: str,
    max_chars: int = brain_durable.DIGEST_MAX_CHARS,
    *,
    reader: Reader | None = None,
) -> dict[str, Any]:
    """The start digest of `harness` for `repo` (`brain digest`): the lines, the text of them, and
    the visibility of the repository that decided them, because a line names none. A store that does
    not answer raises `BrainStoreError`."""
    if not _can_read_shared_index(repo):
        return {"harness": harness, "visibility": _PRIVATE, "lines": [], "text": ""}
    base = reader or _default_reader(repo)
    lines = brain_durable.digest_lines(replace(base, harness=harness), max_chars)
    visibility = _PUBLIC if base.repo_public else _PRIVATE
    return {"harness": harness, "visibility": visibility, "lines": lines, "text": "\n".join(lines)}


def reset_local_searches() -> None:
    """Empty the local tier of the process, as a new process starts; a test starts each case with
    an empty local tier."""
    global _BOUNDED
    with _LOCAL_LOCK:
        _LOCAL_SEARCHES.clear()
    with _BOUNDED_LOCK:
        _BOUNDED = None


__all__ = [
    "BrainRecord",
    "BrainSearch",
    "brain_digest",
    "brain_index_for",
    "list_brain_entries",
    "read_brain_entry",
    "reset_local_searches",
    "search_brain",
]
