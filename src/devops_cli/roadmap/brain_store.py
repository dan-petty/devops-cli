"""The durable entries of the project brain in `valkey-roadmap`: the one proposal function and the
one writer function (#9691, #11728, ADR 0072 items 1 to 3 and 5).

| Key | Holds | Lifetime |
| :--- | :--- | :--- |
| `roadmap:v1:brain-entries[:<owner>/<name>]` | durable entries, one field for each entry id | no TTL |
| `roadmap:v1:brain-pending-ws\\|curator[:<scope>]`, `brain-pending-job:<scope>` | pending proposals | field TTL |
| `roadmap:v1:brain-deny[:<scope>]` | denies: identifier to reason and rev | by reason |
| `roadmap:v1:brain-rev` | one revision counter for each scope | none |
| `roadmap:v1:brain-limits:ws\\|job:*` | the windows of the rate caps | window |

The owner scope has no `<owner>/<name>` suffix (ADR 0022). `<scope>` is `owner` in a record.

**`propose`** is the one door of a proposal. It runs, in this order: caller, schema, identifier,
sources, rights of the origin class, the privacy gate of #9687, deny, dedupe, caps, fill guard,
version guard, write and one ids-only log line. A refusal names its rule and never the value. A
write that the store does not take raises `BrainStoreError`.

**`check_request`** runs the checks of `propose` that read no store. The accept step gives it the
request of each waiting record, because the store user of the endpoint can write the pending hashes
of the workstations directly (#11905). It also gives the rev of the text, and the entry gets this
one (#11930).

**`write_entries`** is the one writer of an entry. Its callers are the accept step of
`brain_proposals` and the restore of `brain_purge`. For each proposal it watches the entries hashes
and the pending hash, sets the entry field with no TTL, keeps each field of the old record that it
does not name, deletes the pending field and, when the scope changed, the field in the old hash, in
one `MULTI`. It leaves an entry that holds the text as it is. A restore gives the record of its
snapshot, and the entry is that record as it is. After the batch of a scope it adds 1 to the counter
of the scope in `brain-rev`.

**A verdict** (`VERDICT_OPS`) is a proposal of the curator that judged an entry and changes no text of
it. It names the rev that it judged. The writer reads the entry inside its `WATCH` and applies the
verdict only when the entry holds that rev and a state that the op can change. So a verdict on an
older text changes nothing, and one verdict applies once. `publish` also checks the stored entry for
private data, because a model made the verdict.

**A record** (`RECORD`, #11855) is the proposal of a client that names the docs line of its own
decision entry. The writer sets `recorded_in` and leaves the text and its rev as they are.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import unicodedata
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Any, Final
from urllib.parse import SplitResult, urljoin, urlsplit

import httpx2
from limits import RateLimitItemPerDay
from limits.storage import RedisStorage
from limits.strategies import MovingWindowRateLimiter

from devops_cli.config.settings import RoadmapBrainConfig, load_settings
from devops_cli.exceptions.roadmap import BrainStoreError
from devops_cli.exceptions.validation import ValidationError
from devops_cli.exceptions.valkey import ValkeyError
from devops_cli.github.repo_ref import RepoRef, service_key
from devops_cli.http.egress import EgressLevel
from devops_cli.http.entry import http_client
from devops_cli.roadmap.brain_gate import GateOrigin, gate_text
from devops_cli.valkey.cache import roadmap_state_tier
from devops_cli.valkey.client import ValkeyClient

logger = logging.getLogger("devops_cli.roadmap.brain")

# The highest record schema that this release reads. A record with a `Note` has schema 2 (#11734),
# and each other record keeps schema 1, so a server of either schema takes it.
SCHEMA: Final[int] = 2
_NOTE_SCHEMA: Final[int] = 2
PLAIN_SCHEMA: Final[int] = 1
OWNER_SCOPE: Final[str] = "owner"
WORKSTATION_CLIENT: Final[str] = "ws-1"

KINDS: Final[tuple[str, ...]] = ("insight", "lesson", "decision", "reference", "environment")
CONTENT_OPS: Final[frozenset[str]] = frozenset({"add", "update"})
# A curator op that changes the lifecycle of an entry. It never touches a decision entry.
DECISION_PROTECTED_OPS: Final[frozenset[str]] = frozenset({"retire", "supersede", "merge"})
_WORKSTATION_OPS: Final = frozenset(
    {"add", "update", "tombstone", "stale", "wrong", "confirm", "record"}
)
_JOB_OPS: Final = frozenset({"add", "wrong"})
# What each verdict of the brain review sets (#11728): the review state and the visibility, the
# state of an entry that ends, or the label that both entries of a pair hold.
_APPROVALS: Final[Mapping[str, tuple[str, str]]] = {
    "approve": ("approved", "private"),
    "publish": ("approved", "public"),
    "refuse": ("refused", "private"),
}
_END_STATES: Final[Mapping[str, str]] = {
    "stale": "stale",
    "retire": "retired",
    "supersede": "superseded",
}
_PAIR_LABELS: Final[Mapping[str, str]] = {
    "distinct": "distinct_from",
    "conflict": "conflict_with",
}
VERDICT_OPS: Final[frozenset[str]] = frozenset(
    {*_APPROVALS, *_END_STATES, *_PAIR_LABELS, "confirm", "restore"}
)
# The states that a verdict of the lifecycle can change.
_FROM_STATES: Final[Mapping[str, tuple[str, ...]]] = {
    "stale": ("active",),
    "retire": ("active", "stale"),
    "supersede": ("active", "stale"),
    "confirm": ("active", "stale"),
    "restore": ("stale", "retired", "superseded"),
}
# The op of a client that deleted its note, and the mark that the retired entry gets.
TOMBSTONE: Final[str] = "tombstone"
# The op of a client that names the docs line of its decision, and the form of that link. Each
# output line of the entry holds the link, so it has no space and no control character.
RECORD: Final[str] = "record"
_RECORD_LINK_RE: Final = re.compile(r"path:[\w.-]+(?:/[\w.-]+)*(?:#[\w.-]+)?")
# The fields that only an entry that ended holds.
_END_FIELDS: Final = ("invalid_at", "superseded_by", "ended_by")
_CURATOR_OPS: Final = CONTENT_OPS | VERDICT_OPS | {"merge"}
OPS: Final[frozenset[str]] = _WORKSTATION_OPS | _JOB_OPS | _CURATOR_OPS
"""Each op that `propose` takes from one of the origins."""
# The days from a confirm to the next review, by kind. A decision entry is never due.
REVIEW_DAYS: Final[Mapping[str, int]] = {
    "insight": 60,
    "environment": 60,
    "reference": 90,
    "lesson": 90,
}
_MAX_LABELS: Final[int] = 20
# A repository that a text names: a `gh:` link, an address of GitHub, or a reference of GitHub to
# an item or a commit (`owner/name#12`, `owner/name@0123abc`). `owner/name` alone is no match,
# because a path has the same form. GitHub limits an owner to 39 and a name to 100 characters.
_REPOSITORY: Final[str] = r"[\w.-]{1,39}/[\w.-]{1,100}"
_REPOSITORY_RE: Final = re.compile(
    rf"(?:\bgh:|\bgithub(?:usercontent)?\.com[/:])({_REPOSITORY})"
    rf"|({_REPOSITORY})(?:#\d|@[0-9a-f]{{7,40}}\b)",
    re.IGNORECASE,
)
_JOB_KINDS: Final = frozenset({"insight", "lesson"})
_TOPIC_RE: Final = re.compile(r"(?:check|test|tool|path|items):\S[^\n]*")
# `run:` is the name of a run that sent the lesson of an entry (#11863).
_LINK_KINDS: Final = ("gh:", "adr:", "path:", "url:", "run:")
_WEB_SCHEMES: Final = ("http:", "https:")
_DAY: Final[int] = 86_400
_PENDING_TTL: Final = {
    GateOrigin.WORKSTATION: 45 * _DAY,
    GateOrigin.CURATOR: 45 * _DAY,
    GateOrigin.JOB: 7 * _DAY,
}
_DENY_TTL: Final = {"tombstone": 30 * _DAY, "capacity": 90 * _DAY}
_DENY_REASONS: Final = frozenset({"wrong", "purged", "tombstone", "capacity"})
_STATE_NAMES: Final = {"active": "accepted"}
_MAX_VARIANTS: Final[int] = 3
_MAX_TITLE: Final[int] = 200
MAX_LINKS: Final[int] = 20
_MAX_SOURCE: Final[int] = 2_048
_FILL_LIMIT: Final[float] = 0.70
_MIN_MAJOR: Final[int] = 9
_WRITE_TRIES: Final[int] = 3
_SCAN_COUNT: Final[int] = 500
_STALE_DAYS: Final[int] = 60
_RETIRED_DAYS: Final[int] = 30
_LINK_HOPS: Final[int] = 3
# The limit of one read of a link check. The default read limit is for a model answer: one silent
# host would use the full time of the accept run.
_LINK_TIMEOUT_SECONDS: Final[float] = 10.0
_REDIRECTS: Final = frozenset({301, 302, 303, 307, 308})
_SECURITY: Final = "security"
MARKS: Final[tuple[str, ...]] = ("injection", "action", _SECURITY)
# The form of the id of an entry and of a proposal, which `h16` gives.
ID_RE: Final = re.compile(r"[0-9a-f]{16}")
# The fields of a note that an entry holds beside its provenance.
_NOTE_FIELDS: Final = ("valid_from", "review_by", _SECURITY)


@dataclass(frozen=True)
class Caller:
    """Who calls `propose`. The library sets the origin class and the client from it, never from
    the request: the brain server is `workstation` with the client of its token, `publish` is
    `job` with the engine, a run of the brain is `curator`. A job names the repository and the
    run uid of its run."""

    origin: GateOrigin
    client: str
    scope: str = ""
    run: str = ""
    harness: str = ""
    session: str = ""


WORKSTATION_CALLER: Final = Caller(GateOrigin.WORKSTATION, WORKSTATION_CLIENT, harness="devops-cli")
CURATOR_CALLER: Final = Caller(GateOrigin.CURATOR, "curator")


class Harness(StrEnum):
    """The agent harnesses whose memory notes the brain takes."""

    CLAUDE_CODE = "claude-code"
    KILO = "kilo"


class Adapter(StrEnum):
    """The adapters that send a note. A record that no adapter sent names `devops-cli`."""

    MEMORY = "memory"


@dataclass(frozen=True)
class Note:
    """The fields of an `add` that names more than a text (#11734): the repository that the note
    comes from, the harness that wrote it, the adapter that sent it, its validity dates and the
    security class. An adapter is always a private source, because it reads a private folder."""

    repository: str
    harness: Harness | None = None
    adapter: Adapter | None = None
    valid_from: datetime | None = None
    review_by: datetime | None = None
    security: bool = False


@dataclass(frozen=True)
class ProposalRequest:
    """One proposal that a caller sends. `identifier` names the entry of an op on an entry that
    exists (`update`, `record`, `tombstone`, the feedback ops and each curator op but `add`), also
    in the form `entry:<id>` that a search prints. `origin_key` gives the identifier of a new
    workstation note, and `topic` the one of a job topic. A verdict names in `target_rev` the rev
    that it judged, and a verdict on a pair names the second entry in `other` and its rev in
    `other_rev`. `private_source` says that the text comes from a repository that is not public: the
    pod of the brain endpoint cannot look that up (#11655). `note` holds the fields of record schema
    2. A request with a note is an `add` to the repository of the note or to the owner scope. A
    `record` has no text, and its one source is the docs line of the decision."""

    op: str
    kind: str
    scope: str
    title: str = ""
    body: str = ""
    identifier: str = ""
    origin_key: str = ""
    topic: str = ""
    sources: tuple[str, ...] = ()
    schema: int = PLAIN_SCHEMA
    target_rev: str = ""
    other: str = ""
    other_rev: str = ""

    private_source: bool = False
    note: Note | None = None

    def __post_init__(self) -> None:
        if self.op == RECORD and (self.title or self.body or _record_link(self.sources) is None):
            raise ValidationError(
                "A record names one docs line in the form path:docs/adr/0001.md and no text.",
                field="recorded_in",
            )
        if self.note is None:
            return
        scopes = (OWNER_SCOPE, self.note.repository.casefold())
        if self.op != "add" or self.scope.casefold() not in scopes:
            raise ValidationError(
                "A note is an add to its repository or to the owner scope.", field="note"
            )

    @property
    def record_schema(self) -> int:
        """The lowest schema that holds each field of the request."""
        return PLAIN_SCHEMA if self.note is None else _NOTE_SCHEMA

    @property
    def is_private_source(self) -> bool:
        """Whether the text comes from a private place: the caller says so, or the entry goes to the
        owner scope, or an adapter read a note."""
        noted = self.note is not None and self.note.adapter is not None
        return self.private_source or noted or self.scope.casefold() == OWNER_SCOPE

    @property
    def judged(self) -> dict[str, str]:
        """What a verdict names: the rev that it judged and the second entry of a pair. Only the
        names that the request gives."""
        names = {
            "target_rev": self.target_rev,
            "other": self.other,
            "other_rev": self.other_rev,
        }
        return {name: value for name, value in names.items() if value}

    def value(self) -> dict[str, Any]:
        """The request as the JSON of a command holds it."""
        note = {} if self.note is None else {"note": _note_value(self.note)}
        return {
            "op": self.op,
            "kind": self.kind,
            "scope": self.scope,
            "title": self.title,
            "body": self.body,
            "identifier": self.identifier,
            "sources": list(self.sources),
            "schema": max(self.schema, self.record_schema),
            "private_source": self.is_private_source,
            **note,
        }


def _note_value(note: Note) -> dict[str, Any]:
    """The fields that `note` names, as JSON values."""
    dates = {"valid_from": note.valid_from, "review_by": note.review_by}
    named = {
        "repository": note.repository.casefold(),
        "harness": note.harness,
        "adapter": note.adapter,
        **{name: _now_text(date) for name, date in dates.items() if date is not None},
        "security": note.security,
    }
    return {name: value for name, value in named.items() if value}


@dataclass(frozen=True)
class ProposeResult:
    """What `propose` gave. `status` is `pending` (written), `known` (the store holds the rev, in
    `state`), `refused` (with `rule`), `refused_cap` (with the cap in `rule`) or `store full`."""

    status: str
    id: str = ""
    state: str = ""
    rule: str = ""
    scope: str = ""

    @property
    def ok(self) -> bool:
        """Whether the proposal is held, new or known."""
        return self.status in ("pending", "known")

    @property
    def is_final(self) -> bool:
        """Whether a rule refuses the request each time. A full hash or an old server can change."""
        return self.status == "refused" and self.rule != "version"

    @property
    def answer(self) -> str:
        """The answer as one word: `pending`, `known:<state>`, or the refusal with its rule."""
        if self.status == "known":
            return f"known:{self.state}"
        if self.ok:
            return self.status
        return f"{self.status}:{self.rule}" if self.rule else self.status

    def value(self) -> dict[str, Any]:
        """The result as the JSON of a command holds it."""
        return {
            "status": self.status,
            "answer": self.answer,
            "id": self.id,
            "state": self.state,
            "rule": self.rule,
            "scope": self.scope,
        }


@dataclass(frozen=True)
class WriteOutcome:
    """What `write_entries` did with one proposal: `written`, `skipped` (the pending field was
    gone, so another writer took it), `missing` (an `update` of an entry that the store does not
    hold), `known` (the entry holds this text), `refused_cap` (the entry does not fit its hash) or
    `refused` (the verdict, the tombstone or the record does not fit its entry, for the reason in
    `rule`)."""

    id: str
    status: str
    rule: str = ""


@dataclass(frozen=True)
class _Right:
    kinds: frozenset[str]
    ops: frozenset[str]
    limits: str


_RIGHTS: Final[Mapping[GateOrigin, _Right]] = {
    GateOrigin.WORKSTATION: _Right(frozenset(KINDS), _WORKSTATION_OPS, "ws"),
    GateOrigin.JOB: _Right(_JOB_KINDS, _JOB_OPS, "job"),
    GateOrigin.CURATOR: _Right(frozenset(KINDS), _CURATOR_OPS, ""),
}


def is_record_link(value: object) -> bool:
    """Whether `value` is a `path:` link that a decision entry can hold in `recorded_in`."""
    return (
        isinstance(value, str)
        and len(value) <= _MAX_TITLE
        and _RECORD_LINK_RE.fullmatch(value) is not None
    )


def _record_link(sources: object) -> str | None:
    """The docs line that a record names: its one source. None for any other sources."""
    match sources:
        case [link] if is_record_link(link):
            return str(link)
    return None


def h16(*parts: str) -> str:
    """16 hex characters of the hash of `parts`."""
    return hashlib.sha256("\x00".join(parts).encode("utf-8")).hexdigest()[:16]


def rev_of(body: str, op: str = "add") -> str:
    """The rev of a body: the sha256 of its normalized text. An op that carries no body takes the
    op in the hash, so its rev never equals the rev of an entry."""
    text = unicodedata.normalize("NFC", body).replace("\r\n", "\n").replace("\r", "\n")
    text = "\n".join(line.rstrip() for line in text.strip().split("\n"))
    return hashlib.sha256((text if op in CONTENT_OPS else f"{op}\x00{text}").encode()).hexdigest()


def note_identifier(client: str, harness: str, repository: str, key: str) -> str:
    """The identifier of the note `key`. Two repositories and two harnesses can hold a note of one
    name, so the identifier names both."""
    return h16(client, harness, repository.casefold(), key)


def request_rev(request: ProposalRequest) -> str:
    """The rev of the text of `request`. The rev of a note also covers its title, its kind and its
    class: a change of one of them is a new text."""
    if request.op == TOMBSTONE:
        return rev_of("", TOMBSTONE)
    if request.op == RECORD:
        return rev_of(request.sources[0], RECORD)
    text = request.body
    if request.note is not None:
        text = "\x00".join([request.title, request.kind, str(request.note.security), text])
    return rev_of(text, request.op)


def scope_key(kind: str, scope: str) -> str:
    """The key of `kind` for `scope`: the owner scope has the installation form."""
    return service_key(kind) if scope == OWNER_SCOPE else RepoRef(scope).valkey_key(kind)


def entries_key(scope: str) -> str:
    """The key of the hash of the durable entries of `scope`."""
    return scope_key("brain-entries", scope)


def pending_key(origin: GateOrigin, scope: str) -> str:
    """The key of the pending hash of an origin class in `scope`."""
    return scope_key(f"brain-pending-{_pending_kind(origin)}", scope)


def deny_key(scope: str) -> str:
    """The key of the deny hash of `scope`."""
    return scope_key("brain-deny", scope)


def rev_key() -> str:
    """The key of the hash of the revision counters, one field for each scope."""
    return service_key("brain-rev")


def _pending_kind(origin: GateOrigin) -> str:
    return {GateOrigin.WORKSTATION: "ws", GateOrigin.JOB: "job", GateOrigin.CURATOR: "curator"}[
        origin
    ]


def known_scopes() -> tuple[str, ...]:
    """The owner scope and each repository of `service.repos`: the scopes that the caps measure."""
    repos = dict.fromkeys(repo.casefold() for repo in load_settings().service.repos)
    return (OWNER_SCOPE, *repos)


def store_client() -> ValkeyClient:
    """The client of `valkey-roadmap`, or `BrainStoreError` when no store is configured."""
    tier = roadmap_state_tier()
    if tier is None:
        raise BrainStoreError(
            "The brain store is not configured: roadmap.state.url names no Valkey"
        )
    return tier.client


def hash_fields(key: str, *, client: Any = None) -> dict[str, Any]:
    """The fields of the hash `key` as text, each with its raw value, from one `HGETALL`. A store
    that does not answer raises `BrainStoreError`."""
    connection = client or store_client()
    try:
        raw = connection.execute("HGETALL", key)
    except ValkeyError as exc:
        raise BrainStoreError(f"The brain store failed HGETALL: {type(exc).__name__}") from exc
    if isinstance(raw, Mapping):
        pairs: list[tuple[Any, Any]] = list(raw.items())
    else:
        flat = list(raw) if isinstance(raw, (list, tuple)) else []
        pairs = list(zip(flat[::2], flat[1::2], strict=False))
    return {
        (name.decode("utf-8", "replace") if isinstance(name, bytes) else str(name)): value
        for name, value in pairs
    }


def entries_of(scope: str, *, client: Any = None) -> dict[str, dict[str, Any]]:
    """The durable entries of `scope`, by identifier, from `HGETALL` of its entries hash. A field
    that starts `_` (the canary) and a value that holds no JSON object are left out. A store that
    does not answer raises `BrainStoreError`."""
    found: dict[str, dict[str, Any]] = {}
    for name, raw_value in hash_fields(entries_key(scope.casefold()), client=client).items():
        record = _json(raw_value)
        if name.startswith("_") or record is None:
            continue
        found[name] = record
    return found


def entry_of(scope: str, identifier: str, *, client: ValkeyClient) -> dict[str, Any] | None:
    """The durable entry `identifier` of `scope`, or None when the store holds none. A store that
    does not answer raises `BrainStoreError`."""
    return _json(_send(client, "HGET", entries_key(scope), identifier))


def entries_at_cap(scope: str, grown: int = 0) -> bool:
    """Whether one more entry of `grown` bytes in `scope` passes the count cap, the byte cap of the
    scope, or the byte cap of all entries. The check reads only, so a plan writes nothing."""
    client, config = store_client(), load_settings().roadmap.brain
    try:
        found = _over_caps(client.execute, config, scope.casefold(), grown)
    except ValkeyError as exc:
        raise BrainStoreError(f"The brain store failed HLEN: {type(exc).__name__}") from exc
    return found


def _send(client: ValkeyClient, *words: Any) -> Any:
    """Send one command. A failure raises `BrainStoreError` with the command name."""
    try:
        return client.execute(*words)
    except ValkeyError as exc:
        raise BrainStoreError(f"The brain store failed {words[0]}: {type(exc).__name__}") from exc


def _batch(client: ValkeyClient, commands: Sequence[Sequence[Any]]) -> list[Any]:
    """Send commands in one round trip. A failure raises `BrainStoreError` with the first command."""
    try:
        return client.pipeline(commands)
    except ValkeyError as exc:
        raise BrainStoreError(
            f"The brain store failed {commands[0][0]}: {type(exc).__name__}"
        ) from exc


def _json(raw: bytes | str | None) -> dict[str, Any] | None:
    """The record that `raw` holds, or None for a missing or foreign field."""
    if raw is None:
        return None
    try:
        record = json.loads(raw)
    except ValueError, RecursionError:
        return None
    return record if isinstance(record, dict) else None


def _now_text(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat(timespec="seconds")


# ── propose ───────────────────────────────────────────────────────────────────────────────


@dataclass
class _Draft:
    """What the checks of `propose` share: the request, the ids that it gives, and the gate marks."""

    caller: Caller
    request: ProposalRequest
    config: RoadmapBrainConfig
    moment: datetime
    identifier: str = ""
    rev: str = ""
    pid: str = ""
    marks: list[str] = field(default_factory=list)
    gate_private: bool = False
    variants: list[dict[str, Any]] = field(default_factory=list)

    @property
    def scope(self) -> str:
        return self.request.scope

    @property
    def origin(self) -> GateOrigin:
        return self.caller.origin


def _refuse(rule: str, draft: _Draft | None = None) -> ProposeResult:
    return ProposeResult(
        "refused", id=draft.pid if draft else "", rule=rule, scope=draft.scope if draft else ""
    )


def _check_caller(caller: Caller) -> ProposeResult | None:
    """The origin class and the client come from the caller; a job also names its repository and
    its run."""
    if not caller.client:
        return _refuse("caller")
    if caller.origin is GateOrigin.JOB and not (caller.scope and caller.run):
        return _refuse("caller")
    return None


def _check_text(draft: _Draft) -> ProposeResult | None:
    """UTF-8 can encode each text of the request. Half of a surrogate pair is no character, so no
    output can hold it. The rule is not `schema`, for the reason that `_check_identifier` gives."""
    request = draft.request
    texts = [request.title, request.body, request.topic, request.origin_key, *request.sources]
    try:
        "\n".join([*texts, *request.judged.values()]).encode()
    except UnicodeEncodeError:
        return _refuse("text", draft)
    return None


def _check_schema(draft: _Draft) -> ProposeResult | None:
    """One record a call: a known op and kind, a title and a body in the limits, a schema that
    this release reads, sources of a known form, and a topic for a job only."""
    request, config, is_job = draft.request, draft.config, draft.origin is GateOrigin.JOB
    limit = config.variant_max_bytes if is_job else config.entry_max_bytes
    if request.schema > SCHEMA:
        return _refuse("schema", draft)
    if len(request.title) > _MAX_TITLE or request.kind not in (
        *KINDS,
        *(("",) if request.op != "add" else ()),
    ):
        return _refuse("schema", draft)
    if request.op in CONTENT_OPS and not (request.title.strip() and request.body.strip()):
        return _refuse("schema", draft)
    if len(request.body.encode("utf-8")) > limit or len(request.sources) > MAX_LINKS:
        return _refuse("schema", draft)
    if any(len(source) > _MAX_SOURCE for source in request.sources):
        return _refuse("schema", draft)
    if (is_job and not _TOPIC_RE.fullmatch(request.topic)) or (request.topic and not is_job):
        return _refuse("schema", draft)
    if request.op not in CONTENT_OPS and not request.identifier:
        return _refuse("schema", draft)
    return None


def _check_identifier(draft: _Draft) -> ProposeResult | None:
    """The identifier that a request names has the form of an id. The rule is not `schema`: no later
    release takes another one, so the client keeps no copy of the record."""
    named = draft.request.identifier
    if named and not ID_RE.fullmatch(named.removeprefix("entry:")):
        return _refuse("identifier", draft)
    return None


def _check_sources(draft: _Draft) -> ProposeResult | None:
    """Each web address of the sources is one that the accept step can read. The rule is not
    `schema`, for the reason that `_check_identifier` gives."""
    links = [ref for ref in source_links(draft.request.sources) if ref.startswith("url:")]
    return _refuse("source", draft) if any(_address(ref) is None for ref in links) else None


def _check_rights(draft: _Draft) -> ProposeResult | None:
    """The rights table: each origin class writes only its kinds, scopes and ops."""
    right, request, caller = _RIGHTS[draft.origin], draft.request, draft.caller
    if (request.kind and request.kind not in right.kinds) or request.op not in right.ops:
        return _refuse("rights", draft)
    allowed = (caller.scope.casefold(),) if draft.origin is GateOrigin.JOB else known_scopes()
    named = request.scope if request.note is None else request.note.repository
    if not {request.scope.casefold(), named.casefold()} <= set(allowed):
        return _refuse("rights", draft)
    return None


def _identify(draft: _Draft) -> None:
    """The identifier, the rev and the proposal id of the request. The names of a verdict are part
    of its id, so a verdict on a new text is a new proposal."""
    request, caller, note = draft.request, draft.caller, draft.request.note
    scope = request.scope.casefold()
    if request.identifier:
        draft.identifier = request.identifier.removeprefix("entry:")
    elif draft.origin is GateOrigin.JOB:
        draft.identifier = h16("jobs", scope, request.kind, request.topic)
    elif draft.origin is GateOrigin.CURATOR:
        draft.identifier = h16("curator", scope, request.origin_key or request.title)
    elif note is not None:
        harness, key = note.harness or caller.harness, request.origin_key or request.title
        draft.identifier = note_identifier(caller.client, harness, note.repository, key)
    else:
        draft.identifier = h16(caller.client, caller.harness, request.origin_key or request.title)
    draft.rev = request_rev(request)
    named = [f"{name}={value}" for name, value in request.judged.items()]
    draft.pid = h16(scope, draft.identifier, draft.rev, *named)


def _check_gate(draft: _Draft) -> ProposeResult | None:
    """The gate of #9687 over each text of the request and the names of its caller. A refusal gives
    its rule; a mark goes to the record, and a private finding makes the entry private. The security
    class of a note marks it as a word of that class does."""
    request, names = draft.request, (draft.caller.client, draft.caller.harness)
    text = "\n".join([request.title, request.body, request.topic, *request.sources, *names])
    private = draft.origin is GateOrigin.WORKSTATION and request.is_private_source
    result = gate_text(text, origin=draft.origin, private_source=private or request.private_source)
    if result.refused is not None:
        return _refuse(result.refused, draft)
    named = {_SECURITY} if request.note is not None and request.note.security else set()
    draft.marks = [mark for mark in MARKS if getattr(result, mark) or mark in named]
    draft.gate_private = bool(result.private_rules or named)
    return None


def _check_request(draft: _Draft, *, waits: bool = False) -> ProposeResult | None:
    """The checks that read no store. They give the draft its ids and its marks. An older release
    took a web address that cannot be read (#11851), so a request that `waits` keeps it, and its
    link gets `checked: false`."""
    refusal = (
        _check_caller(draft.caller)
        or _check_text(draft)
        or _check_schema(draft)
        or _check_identifier(draft)
        or (None if waits else _check_sources(draft))
        or _check_rights(draft)
    )
    if refusal is not None:
        return refusal
    _identify(draft)
    return _check_gate(draft)


@dataclass(frozen=True)
class RequestCheck:
    """What the checks of a request give: the `rule` that refuses it, or an empty text with the
    `rev` and the `marks` of its text and whether the text is private."""

    rule: str = ""
    rev: str = ""
    marks: tuple[str, ...] = ()
    gate_private: bool = False


def check_request(caller: Caller, request: ProposalRequest) -> RequestCheck:
    """Check the request of a waiting record as `propose` does. It reads and writes no store, so
    deny, dedupe, caps and guards are no part of it."""
    draft = _Draft(caller, request, load_settings().roadmap.brain, datetime.now(UTC))
    refusal = _check_request(draft, waits=True)
    if refusal is not None:
        return RequestCheck(refusal.rule)
    return RequestCheck(rev=draft.rev, marks=tuple(draft.marks), gate_private=draft.gate_private)


def _check_deny(client: ValkeyClient, draft: _Draft) -> ProposeResult | None:
    """A deny of `wrong` or `purged` refuses each rev; `capacity` refuses its rev; `tombstone`
    refuses nothing. Only the curator op `restore` passes a deny."""
    if draft.request.op == "restore":
        return None
    denied = _json(_send(client, "HGET", deny_key(draft.scope.casefold()), draft.identifier))
    if denied is None:
        return None
    reason = str(denied.get("reason", ""))
    if reason in ("wrong", "purged") or (reason == "capacity" and denied.get("rev") == draft.rev):
        return _refuse(f"deny:{reason}", draft)
    return None


def holds_text(entry: Mapping[str, Any] | None, rev: str) -> bool:
    """Whether `entry` holds the text of `rev`, so an `add` or an `update` of it changes nothing. The
    text of a deleted note is not held: its client can write the same note again."""
    return entry is not None and entry.get("rev") == rev and entry.get("ended_by") != TOMBSTONE


def _known(client: ValkeyClient, draft: _Draft) -> ProposeResult | None:
    """The rev in a state that the store holds: pending in any pending hash, or the rev of an entry
    of the scope. A job reads only its own pending hash. It answers `known:<state>` and charges no
    cap. The text of a deleted note is not known, before and after the accept step, so its client
    can write the same note again."""
    scope = draft.scope.casefold()
    if draft.origin is GateOrigin.JOB:
        key = pending_key(GateOrigin.JOB, scope)
        if _send(client, "HEXISTS", key, draft.pid):
            return ProposeResult("known", id=draft.pid, state="pending", scope=scope)
        return None
    keys = [pending_key(origin, scope) for origin in GateOrigin]
    tombstone = h16(scope, draft.identifier, rev_of("", TOMBSTONE))
    *held, deleted, raw = _batch(
        client,
        [
            *(("HEXISTS", key, draft.pid) for key in keys),
            ("HEXISTS", pending_key(GateOrigin.WORKSTATION, scope), tombstone),
            ("HGET", entries_key(scope), draft.identifier),
        ],
    )
    if any(held):
        return ProposeResult("known", id=draft.pid, state="pending", scope=scope)
    entry = _json(raw)
    if deleted or entry is None or entry.get("ended_by") == TOMBSTONE:
        return None
    recorded = draft.request.op == RECORD and entry.get("recorded_in") in draft.request.sources
    if recorded or (draft.request.op in CONTENT_OPS and holds_text(entry, draft.rev)):
        state = str(entry.get("state", "active"))
        return ProposeResult(
            "known", id=draft.pid, state=_STATE_NAMES.get(state, state), scope=scope
        )
    return None


def _check_decision_ops(client: ValkeyClient, draft: _Draft) -> ProposeResult | None:
    """A curator op that retires, supersedes or merges a decision entry is refused, and so is one
    that names the kind `decision`."""
    if draft.request.op not in DECISION_PROTECTED_OPS:
        return None
    entry = _json(_send(client, "HGET", entries_key(draft.scope.casefold()), draft.identifier))
    if "decision" in (draft.request.kind, (entry or {}).get("kind")):
        return _refuse("decision", draft)
    return None


def _check_own(client: ValkeyClient, draft: _Draft) -> ProposeResult | None:
    """A workstation client confirms and records only its own entries, and records only a
    decision."""
    op = draft.request.op
    if draft.origin is not GateOrigin.WORKSTATION or op not in ("confirm", RECORD):
        return None
    entry = _json(_send(client, "HGET", entries_key(draft.scope.casefold()), draft.identifier))
    if client_of(entry) != draft.caller.client:
        return _refuse("rights", draft)
    if op == RECORD and (entry or {}).get("kind") != "decision":
        return _refuse("kind", draft)
    return None


def client_of(record: Mapping[str, Any] | None) -> str | None:
    """The client that wrote an entry or a pending proposal; None when the record names none."""
    provenance = (record or {}).get("provenance")
    return provenance.get("client") if isinstance(provenance, dict) else None


def _take_back(client: ValkeyClient, draft: _Draft) -> ProposeResult | None:
    """What a tombstone does before the accept step: it deletes each pending text that the client
    sent for the note, so no later run writes it. None means that an entry of the client still
    stands, and the accept step must end it.

    The read of the entry comes after the delete. The accept step writes an entry and deletes its
    pending field in one transaction, so a text that this delete did not find is in the entry."""
    if draft.request.op != TOMBSTONE:
        return None
    scope, name = draft.scope.casefold(), draft.identifier
    key = pending_key(draft.origin, scope)
    own = [
        pid
        for pid, raw in hash_fields(key, client=client).items()
        if (record := _json(raw)) is not None
        and record.get("identifier") == name
        and str(record.get("op")) in CONTENT_OPS
        and client_of(record) == draft.caller.client
    ]
    if own:
        _send(client, "HDEL", key, *own)
    entry = entry_of(scope, name, client=client)
    if client_of(entry) != draft.caller.client:
        if own:
            return ProposeResult("known", id=draft.pid, state="withdrawn", scope=scope)
        return _refuse("rights", draft)
    if (entry or {}).get("ended_by") == TOMBSTONE:
        return ProposeResult("known", id=draft.pid, state="retired", scope=scope)
    return None


def _job_topic(client: ValkeyClient, draft: _Draft) -> ProposeResult | None:
    """A job record with a known topic adds its run to the variant of the same rev, or adds a
    variant (at most 3 for each topic); it makes no new proposal. A fourth body joins the variant
    with the most runs. Only a record of the same op is the topic: a `wrong` flag is no variant of
    a lesson, and a lesson is no variant of a flag (#11727).

    The write reads the record again inside its `WATCH`, so it loses no text of another run. The
    review can take the record away before that (#11863). Then the text is a new proposal."""
    scope = draft.scope.casefold()
    key = pending_key(GateOrigin.JOB, scope)
    name = _topic_field(client, key, draft)
    if name is None:
        return None
    joined = [False]

    def decide(read: Callable[..., Any]) -> list[tuple[Any, ...]]:
        record = _json(read("HGET", key, name))
        joined[0] = record is not None
        return [] if record is None else [_kept_field(key, name, _joined(record, draft))]

    _transact(client, [key], decide, lambda: joined[0])
    return ProposeResult("known", id=name, state="pending", scope=scope) if joined[0] else None


def _topic_field(client: ValkeyClient, key: str, draft: _Draft) -> str | None:
    """The field of the pending record with the identifier and the op of `draft`, or None."""
    cursor = 0
    while True:
        cursor, fields = client.hscan(key, cursor, _SCAN_COUNT)
        for name, raw in fields.items():
            record = _json(raw) or {}
            found = (record.get("identifier"), record.get("op"))
            if found == (draft.identifier, draft.request.op):
                return str(name)
        if cursor == 0:
            return None


def _joined(record: Mapping[str, Any], draft: _Draft) -> dict[str, Any]:
    """`record` with the run and the text of `draft`. `unread` of a variant names the runs that
    joined it with another text, which the record does not hold."""
    run, variants = draft.caller.run, [dict(held) for held in record.get("variants", ())]
    match = next((held for held in variants if held.get("rev") == draft.rev), None)
    if match is None and len(variants) < _MAX_VARIANTS:
        text = {"title": draft.request.title, "body": draft.request.body}
        variants.append({"rev": draft.rev, **text, "runs": [run]})
    else:
        target = match or max(variants, key=lambda held: len(held.get("runs", [])))
        if run not in target["runs"]:
            target["runs"] = [*target["runs"], run]
            if match is None:
                target["unread"] = [*target.get("unread", ()), run]
    return {**record, "variants": variants}


def _kept_field(key: str, name: str, record: Mapping[str, Any]) -> tuple[Any, ...]:
    """The command that writes `record` to a pending field and keeps the end of the field."""
    payload = json.dumps(record, sort_keys=True)
    return ("HSETEX", key, "KEEPTTL", "FIELDS", 1, name, payload)


def settle_job(scope: str, name: str, judged: Mapping[str, Collection[str]]) -> None:
    """Take the runs of `judged`, by rev, out of the pending job field `name` of `scope`, after the
    review decided them (#11863). A variant with another run stays, the first one that stays gives
    the text of the record, and the field goes with its last variant."""
    client, key, wrote = store_client(), pending_key(GateOrigin.JOB, scope), [False]

    def decide(read: Callable[..., Any]) -> list[tuple[Any, ...]]:
        record = _json(read("HGET", key, name))
        wrote[0] = record is not None
        if record is None:
            return []
        kept: list[dict[str, Any]] = []
        for variant in record.get("variants", ()):
            done = judged.get(variant["rev"], ())
            runs = {
                field: [run for run in variant[field] if run not in done]
                for field in ("runs", "unread")
                if field in variant
            }
            if runs["runs"]:
                kept.append({**variant, **runs})
        if not kept:
            return [("HDEL", key, name)]
        text = _without(kept[0], "runs", "unread")
        return [_kept_field(key, name, {**record, **text, "variants": kept})]

    _transact(client, [key], decide, lambda: wrote[0])


def _measure(
    client: ValkeyClient, scopes: Sequence[str], origin: GateOrigin | None = None
) -> dict[str, int]:
    """The bytes of each brain hash of the scopes, in one pipeline of `MEMORY USAGE <key> SAMPLES 0`
    (a missing key gives 0). With origin `job`, only the hashes that the user `sweep` reads."""
    keys: list[str] = []
    for scope in scopes:
        if origin is GateOrigin.JOB:
            keys.append(pending_key(GateOrigin.JOB, scope))
            keys.append(deny_key(scope))
            if scope != OWNER_SCOPE:
                keys.append(RepoRef(scope).valkey_key("brain-jobdigest"))
            continue
        keys.append(entries_key(scope))
        keys.extend(pending_key(pending, scope) for pending in GateOrigin)
        keys.append(deny_key(scope))
        if scope != OWNER_SCOPE:
            keys.append(RepoRef(scope).valkey_key("brain-jobdigest"))
    replies = _batch(client, [("MEMORY", "USAGE", key, "SAMPLES", 0) for key in keys])
    return {key: int(reply or 0) for key, reply in zip(keys, replies, strict=True)}


def measure_hashes(client: ValkeyClient, scopes: Sequence[str]) -> dict[str, int]:
    """The bytes of each brain hash of `scopes`, by key (the state gauges of the brain endpoint)."""
    return _measure(client, scopes)


type _Window = tuple[RateLimitItemPerDay, tuple[str, ...]]


def _windows(client: ValkeyClient, draft: _Draft) -> tuple[MovingWindowRateLimiter, list[_Window]]:
    """The moving windows of the caller (`limits` over the pool of the client): a workstation
    client has one window a day, and a job has one for its repository and one for its run. A job
    `wrong` flag has its own run window."""
    config, caller = draft.config, draft.caller
    storage = RedisStorage(
        "valkey://",
        connection_pool=client.connection_pool,  # type: ignore[arg-type]
        key_prefix=service_key(f"brain-limits:{_RIGHTS[draft.origin].limits}"),
    )
    windows: list[_Window]
    if draft.origin is GateOrigin.WORKSTATION:
        windows = [(RateLimitItemPerDay(config.ws_per_day), (caller.client,))]
    elif draft.origin is GateOrigin.JOB:
        wrong = draft.request.op == "wrong"
        run_window = (
            (config.job_wrong_per_run, ("wrong", "run", caller.run))
            if wrong
            else (config.job_per_run, ("run", caller.run))
        )
        windows = [
            (RateLimitItemPerDay(config.job_per_day), (caller.scope.casefold(),)),
            (RateLimitItemPerDay(run_window[0]), run_window[1]),
        ]
    else:
        windows = []
    return MovingWindowRateLimiter(storage), windows


def _rate_full(client: ValkeyClient, draft: _Draft) -> bool:
    """Whether a window of the caller is full. It takes nothing from a window. A curator has no
    rate cap."""
    if draft.origin is GateOrigin.CURATOR:
        return False
    limiter, windows = _windows(client, draft)
    try:
        return not all(client.call(limiter.test, item, *names) for item, names in windows)
    except ValkeyError as exc:
        raise BrainStoreError(
            f"The brain store failed the rate caps: {type(exc).__name__}"
        ) from exc


def _rate_charge(client: ValkeyClient, draft: _Draft) -> None:
    """Take a place in each window of the caller, as the write of a new proposal does."""
    if draft.origin is GateOrigin.CURATOR:
        return
    limiter, windows = _windows(client, draft)
    try:
        for item, names in windows:
            client.call(limiter.hit, item, *names)
    except ValkeyError as exc:
        raise BrainStoreError(
            f"The brain store failed the rate caps: {type(exc).__name__}"
        ) from exc


def _caps(draft: _Draft) -> tuple[str, str, str, str]:
    """The names of the count cap, the scope byte cap, the kind byte cap and the total cap of the
    pending hash of the origin class (an empty name for a cap that the class has none of)."""
    return {
        GateOrigin.WORKSTATION: (
            "pending_ws_max",
            "pending_ws_scope_bytes_max",
            "pending_ws_bytes_max",
            "total_bytes_max",
        ),
        GateOrigin.JOB: (
            "pending_job_max",
            "pending_job_scope_bytes_max",
            "pending_job_bytes_max",
            "total_bytes_max",
        ),
        GateOrigin.CURATOR: (
            "pending_curator_max",
            "",
            "pending_curator_bytes_max",
            "total_bytes_max",
        ),
    }[draft.origin]


def _check_caps(client: ValkeyClient, draft: _Draft, size: int) -> ProposeResult | None:
    """The rate caps, the count of the pending hash and the byte caps, with the total of all brain
    hashes. A proposal that does not fit gives `refused_cap` and the reason."""
    config = draft.config
    scope = draft.scope.casefold()
    count_cap, scope_cap, kind_cap, total_cap = _caps(draft)
    if _rate_full(client, draft):
        return ProposeResult("refused_cap", id=draft.pid, rule="rate", scope=scope)
    key = pending_key(draft.origin, scope)
    if int(_send(client, "HLEN", key) or 0) >= getattr(config, count_cap):
        return ProposeResult("refused_cap", id=draft.pid, rule="pending_count", scope=scope)
    measured = tuple(dict.fromkeys([scope, *known_scopes()]))
    usage = _measure(client, measured, draft.origin)
    kind_keys = [pending_key(draft.origin, s) for s in measured]
    if scope_cap and usage.get(key, 0) + size > getattr(config, scope_cap):
        return ProposeResult("refused_cap", id=draft.pid, rule="pending_scope_bytes", scope=scope)
    if sum(usage.get(k, 0) for k in kind_keys) + size > getattr(config, kind_cap):
        return ProposeResult("refused_cap", id=draft.pid, rule="pending_bytes", scope=scope)
    if sum(usage.values()) + size > getattr(config, total_cap):
        return ProposeResult("refused_cap", id=draft.pid, rule="total", scope=scope)
    return None


def check_store(client: ValkeyClient) -> ProposeResult | None:
    """The guards of the store, read from one `INFO` call: `store full` when `used_memory` is 0.70
    of `maxmemory` or more, and the rule `version` when the server is older than Valkey 9.0.

    Hash field expiry needs Valkey 9.0. The version comes from `valkey_version`, because Valkey
    answers `redis_version:7.2.4` for compatibility, and from `redis_version` only for a server
    that gives no `valkey_version`.
    """
    try:
        info = client.info()
    except ValkeyError as exc:
        raise BrainStoreError(f"The brain store failed INFO: {type(exc).__name__}") from exc
    used, limit = int(info.get("used_memory", 0)), int(info.get("maxmemory", 0))
    if limit > 0 and used / limit >= _FILL_LIMIT:
        return ProposeResult("store full", rule="store_full")
    version = str(info.get("valkey_version") or info.get("redis_version") or "0")
    major = version.partition(".")[0]
    if not major.isdigit() or int(major) < _MIN_MAJOR:
        return ProposeResult("refused", rule="version")
    return None


def _record(draft: _Draft) -> dict[str, Any]:
    """The pending record of the request."""
    request, caller = draft.request, draft.caller
    note = {} if request.note is None else _note_value(request.note)
    record: dict[str, Any] = {
        "schema": request.record_schema,
        "id": draft.pid,
        "identifier": draft.identifier,
        "rev": draft.rev,
        "op": request.op,
        "kind": request.kind,
        "title": request.title,
        "body": request.body,
        "scope": request.scope.casefold(),
        "author": caller.client,
        "created_at": _now_text(draft.moment),
        "sources": list(request.sources),
        "origin_class": draft.origin.value,
        "provenance": {
            "client": caller.client,
            "harness": note.get("harness", caller.harness),
            "session": h16(caller.session) if caller.session else "",
            "adapter": note.get("adapter", "devops-cli"),
            **{name: note[name] for name in ("repository",) if name in note},
        },
        **{name: note[name] for name in _NOTE_FIELDS if name in note},
        "gate_private": draft.gate_private,
        "marks": draft.marks,
        **request.judged,
    }
    if draft.origin is GateOrigin.JOB:
        record["topic"] = request.topic
        record["variants"] = [{"rev": draft.rev, "body": request.body, "runs": [caller.run]}]
    return record


def _log(draft: _Draft, outcome: str, rule: str = "") -> None:
    """One log line with ids and rule names only: no title, no body and no link."""
    logger.info(
        json.dumps(
            {
                "event": "brain_propose",
                "id": draft.pid,
                "identifier": draft.identifier,
                "scope": draft.scope.casefold(),
                "origin": draft.origin.value,
                "op": draft.request.op,
                "outcome": outcome,
                "rule": rule,
            }
        )
    )


def propose(
    caller: Caller, request: ProposalRequest, *, now: datetime | None = None
) -> ProposeResult:
    """Write `request` as a pending proposal, or give the answer of the store or the refusal.

    The checks run in this order: those of `_check_request`, deny, dedupe, caps, fill guard, version
    guard, write. A refusal gives its rule, never the value. A write that the store does not take
    raises `BrainStoreError`.
    """
    draft = _Draft(caller, request, load_settings().roadmap.brain, now or datetime.now(UTC))
    refusal = _check_request(draft)
    if refusal is not None:
        _log(draft, refusal.status, refusal.rule)
        return refusal
    client = store_client()
    for check in (_check_deny, _check_decision_ops, _check_own):
        refusal = check(client, draft)
        if refusal is not None:
            _log(draft, refusal.status, refusal.rule)
            return refusal
    answer = (_job_topic if draft.origin is GateOrigin.JOB else _take_back)(client, draft)
    answer = answer or _known(client, draft)
    if answer is not None:
        _log(draft, answer.status, answer.state or answer.rule)
        return answer
    payload = json.dumps(_record(draft), sort_keys=True)
    size = len(payload.encode("utf-8"))
    refusal = _check_caps(client, draft, size)
    if refusal is None and (guard := check_store(client)) is not None:
        refusal = replace(guard, id=draft.pid, scope=draft.scope.casefold())
    if refusal is not None:
        _log(draft, refusal.status, refusal.rule)
        return refusal
    scope = draft.scope.casefold()
    _rate_charge(client, draft)
    written = _send(
        client,
        "HSETEX",
        pending_key(draft.origin, scope),
        "FNX",
        "EX",
        _PENDING_TTL[draft.origin],
        "FIELDS",
        1,
        draft.pid,
        payload,
    )
    result = (
        ProposeResult("pending", id=draft.pid, scope=scope)
        if written
        else ProposeResult("known", id=draft.pid, state="pending", scope=scope)
    )
    _log(draft, result.status)
    return result


def end_pending(origin: GateOrigin, scope: str, names: Sequence[str]) -> None:
    """Give each pending field of `names` the end that `propose` gives a proposal, unless it ends
    before that. A field that a plain `HSET` wrote has no end, and `LT` counts it as the latest."""
    end = (_PENDING_TTL[origin], "LT", "FIELDS", len(names), *names)
    _send(store_client(), "HEXPIRE", pending_key(origin, scope), *end)


# ── deny ──────────────────────────────────────────────────────────────────────────────────


def record_deny(scope: str, identifier: str, reason: str, rev: str = "") -> None:
    """Deny `identifier` in `scope`. `wrong` and `purged` have no TTL and refuse each rev,
    `capacity` has a field TTL of 90 days and refuses `rev`, `tombstone` has one of 30 days and
    refuses nothing. Only the accept step calls it. The writer records the one of a tombstone in
    the transaction of the entry."""
    if reason not in _DENY_REASONS:
        raise BrainStoreError(f"The brain store knows no deny reason {reason}")
    _send(store_client(), *_deny_command(scope.casefold(), identifier, reason, rev))


def _deny_command(scope: str, identifier: str, reason: str, rev: str) -> tuple[Any, ...]:
    """The command that writes one deny, with the field TTL of its reason."""
    key, payload = deny_key(scope), json.dumps({"reason": reason, "rev": rev})
    if reason in _DENY_TTL:
        return ("HSETEX", key, "EX", _DENY_TTL[reason], "FIELDS", 1, identifier, payload)
    return ("HSET", key, identifier, payload)


# ── links ─────────────────────────────────────────────────────────────────────────────────


def _address(ref: str) -> SplitResult | None:
    """The parts of the address that `ref` names, or None for a text that the URL parser refuses,
    such as a host in brackets that is no IPv6 address (`https://[name]`) or a port that is no
    number."""
    try:
        parts = urlsplit(ref.removeprefix("url:"))
        _ = parts.port  # a port that is no number raises here
        return parts
    except ValueError:
        return None


def _link_host(ref: str) -> str:
    parts = _address(ref)
    return "" if parts is None else (parts.hostname or "").casefold()


def check_links(
    refs: Sequence[str], origin: GateOrigin, hosts: Sequence[str]
) -> list[dict[str, Any]]:
    """Each link of an entry with its `checked` flag. A `url:` link of a job entry is not checked
    and no request goes out. For any other origin, a `url:` link to a host of
    `roadmap.brain.url_hosts` gets one `HEAD` at the public level, and it follows a redirect to the
    same host only. A link to another host gets no request, and so does a link that cannot be read.
    `gh:`, `adr:`, `path:` and `run:` links stay as they are: their review resolves them."""
    allowed = {host.casefold() for host in hosts}
    links: list[dict[str, Any]] = []
    client = None
    try:
        for ref in refs:
            checked = False
            if ref.startswith("url:") and origin is not GateOrigin.JOB:
                if _link_host(ref) in allowed:
                    client = client or http_client(
                        EgressLevel.PUBLIC, read_timeout=_LINK_TIMEOUT_SECONDS
                    )
                    checked = _answers(client, ref.removeprefix("url:"))
            links.append({"ref": ref, "checked": checked})
    finally:
        if client is not None:
            client.close()
    return links


def _answers(client: Any, url: str) -> bool:
    """Whether `url` resolves. A host that gives no answer in time, a host at a private address and
    an address that cannot be read say nothing about the entry: it keeps its link with
    `checked: false`."""
    try:
        return _head_resolves(client, url)
    except (httpx2.HTTPError, httpx2.InvalidURL, ValueError) as exc:
        logger.warning("A link check of the project brain failed (%s).", type(exc).__name__)
        return False


def _head_resolves(client: Any, url: str) -> bool:
    """Whether one `HEAD` of `url` answers with a 2xx status, with at most 3 redirects to its own
    host."""
    host = _link_host(url)
    for _ in range(_LINK_HOPS + 1):
        response = client.head(url, follow_redirects=False)
        if response.status_code in _REDIRECTS:
            url = urljoin(url, response.headers.get("location", ""))
            if _link_host(url) != host:
                return False
            continue
        return bool(200 <= response.status_code < 300)
    return False


def source_links(sources: Sequence[str]) -> list[str]:
    """The typed links of the sources of a proposal: a link that starts `gh:`, `adr:`, `path:`,
    `url:` or `run:` stays, and an `http` or `https` source becomes a `url:` link."""
    typed = [s for s in sources if s.startswith(_LINK_KINDS)]
    typed += [f"url:{s}" for s in sources if s.strip().casefold().startswith(_WEB_SCHEMES)]
    return typed


# ── the writer ────────────────────────────────────────────────────────────────────────────


def _entry(
    pending: Mapping[str, Any], old: Mapping[str, Any] | None, moment: datetime
) -> dict[str, Any]:
    """The record of an entry: the old record, then the fields that this release names. A field
    that the writer does not name stays, so a newer release keeps its optional fields. The new text
    makes the entry active, so the fields of its end go."""
    now = _now_text(moment)
    known = {
        "schema": max(pending["schema"], (old or {}).get("schema", PLAIN_SCHEMA)),
        "identifier": pending["identifier"],
        "rev": pending["rev"],
        "kind": pending["kind"] or (old or {}).get("kind", ""),
        "title": pending["title"],
        "body": pending["body"],
        "scope": pending["scope"],
        "visibility": "private",
        "gate_private": bool(pending.get("gate_private")),
        "review_state": "pending_review",
        "links": list(pending.get("links", [])),
        "origin_class": pending["origin_class"],
        "provenance": dict(pending.get("provenance", {})),
        "marks": list(pending.get("marks", [])),
        "state": "active",
        "updated_at": now,
        **{name: pending[name] for name in _NOTE_FIELDS if name in pending},
    }
    entry: dict[str, Any] = _without(old or {}, *_END_FIELDS) | known
    entry.setdefault("created_at", pending.get("created_at", now))
    entry.setdefault("valid_from", now)
    if entry.get(_SECURITY):
        # A caller sets the security class and never clears it, so a later text keeps it (#11734).
        entry["marks"] = [mark for mark in MARKS if mark == _SECURITY or mark in entry["marks"]]
        entry["gate_private"] = True
    return entry


def planned_entry(
    pending: Mapping[str, Any], old: Mapping[str, Any] | None, moment: datetime
) -> dict[str, Any]:
    """The entry that the writer would make of the content proposal `pending` over the entry `old`.
    It writes nothing."""
    return _entry(pending, old, moment)


def _without(record: Mapping[str, Any], *names: str) -> dict[str, Any]:
    """`record` with no field of `names`."""
    return {name: value for name, value in record.items() if name not in names}


def _entry_caps(config: RoadmapBrainConfig, scope: str) -> tuple[int, int]:
    """The count cap and the byte cap of the entries hash of `scope`."""
    if scope == OWNER_SCOPE:
        return config.entries_owner_max, config.entries_owner_bytes_max
    return config.entries_repo_max, config.entries_repo_bytes_max


def _stored(
    read: Callable[..., Any], scopes: Sequence[str], identifier: str
) -> tuple[str | None, dict[str, Any] | None]:
    """The scope and the record of the entry `identifier`, searched in `scopes` in order, or
    `(None, None)` when no hash holds it."""
    for scope in scopes:
        record = _json(read("HGET", entries_key(scope), identifier))
        if record is not None:
            return scope, record
    return None, None


def _over_caps(
    read: Callable[..., Any], config: RoadmapBrainConfig, scope: str, grown: int
) -> bool:
    """Whether one more field of `grown` bytes takes the entries hash of `scope` over its count
    cap, its byte cap, or the byte cap of all entries."""
    count_cap, bytes_cap = _entry_caps(config, scope)
    if int(read("HLEN", entries_key(scope)) or 0) >= count_cap:
        return True
    usage = {
        name: int(read("MEMORY", "USAGE", entries_key(name), "SAMPLES", 0) or 0)
        for name in dict.fromkeys([scope, *known_scopes()])
    }
    return (
        usage[scope] + grown > bytes_cap or sum(usage.values()) + grown > config.entries_bytes_max
    )


def _write_one(
    client: ValkeyClient,
    config: RoadmapBrainConfig,
    pending: Mapping[str, Any],
    moment: datetime,
    restored: Mapping[str, Any] | None,
) -> WriteOutcome:
    """One proposal in one `WATCH`/`MULTI`: the entry field with no TTL, the delete of the pending
    field and, for a scope change, the delete of the field in the old hash. `restored` is the record
    of a snapshot, which the entry then is."""
    scope, identifier, pid, op = (
        pending["scope"],
        pending["identifier"],
        pending["id"],
        pending["op"],
    )
    hash_key = entries_key(scope)
    wait_key = pending_key(GateOrigin(pending["origin_class"]), scope)
    scopes = tuple(dict.fromkeys([scope, *known_scopes()]))
    keys = list(dict.fromkeys([hash_key, wait_key, *(entries_key(name) for name in scopes)]))
    status = ["skipped"]

    def decide(read: Callable[..., Any]) -> list[tuple[Any, ...]]:
        status[0] = "skipped"
        if not read("HEXISTS", wait_key, pid):
            return []
        old_scope, old = _stored(read, scopes, identifier)
        if old is None and op == "update":
            status[0] = "missing"
            return []
        if restored is None and old_scope == scope and holds_text(old, pending["rev"]):
            status[0] = "known"
            return []
        entry = _entry(pending, old, moment) if restored is None else restored
        payload = json.dumps(entry, sort_keys=True)
        if old_scope != scope and _over_caps(read, config, scope, len(payload.encode("utf-8"))):
            status[0] = "refused_cap"
            return []
        commands: list[tuple[Any, ...]] = [("HSET", hash_key, identifier, payload)]
        if old_scope is not None and old_scope != scope:
            commands.append(("HDEL", entries_key(old_scope), identifier))
        commands.append(("HDEL", wait_key, pid))
        status[0] = "written"
        return commands

    _transact(client, keys, decide, lambda: status[0] == "written")
    return WriteOutcome(pid, status[0])


def _transact(
    client: ValkeyClient,
    keys: Sequence[str],
    decide: Callable[[Callable[..., Any]], list[tuple[Any, ...]]],
    has_write: Callable[[], bool],
) -> None:
    """Run `decide` in a `WATCH`/`MULTI` until its commands are written or it gives none
    (`has_write` is false). A write that other writers beat 3 times raises `BrainStoreError`."""
    for _ in range(_WRITE_TRIES):
        try:
            written = client.watch_and_run(keys, decide)
        except ValkeyError as exc:
            raise BrainStoreError(f"The brain store failed MULTI: {type(exc).__name__}") from exc
        if written or not has_write():
            return
    raise BrainStoreError("The brain store lost the write to another writer 3 times")


# ── the verdicts of the review and the tombstone of a client ─────────────────────────────


class _Misfit(Exception):
    """A verdict, a tombstone or a record that does not fit its entry. It holds the rule and never
    leaves the writer."""

    def __init__(self, rule: str) -> None:
        super().__init__(rule)
        self.rule = rule


def texts_of(value: Any) -> list[str]:
    """Each text in a JSON value."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, Mapping):
        return [text for held in value.values() for text in texts_of(held)]
    return [text for held in value for text in texts_of(held)] if isinstance(value, list) else []


def entry_repositories(entry: Mapping[str, Any]) -> frozenset[str]:
    """The casefolded repositories that a stored entry names: its scope, the repository of its note,
    and each `gh:` link, address of GitHub and reference to an item or a commit in its text. The
    owner scope is no repository."""
    found = _REPOSITORY_RE.finditer("\n".join(texts_of(entry)))
    names = (match[1] or match[2] for match in found)
    named = {name.rstrip(".").removesuffix(".git").casefold() for name in names}
    if noted := (entry.get("provenance") or {}).get("repository"):
        named.add(str(noted).casefold())
    return frozenset({str(entry.get("scope", "")).casefold(), *named} - {OWNER_SCOPE})


def _check_public(entry: Mapping[str, Any], public: Collection[str]) -> None:
    """The stored entry can become public: no private finding and no mark at its proposal, a clean
    gate on each text that it holds now, and each repository that it names in `public`. The gate
    reads the text of a job and of a curator as job text, which also finds a public address."""
    if entry.get("gate_private") is not False:
        raise _Misfit("private")
    if entry.get("marks") != []:
        raise _Misfit("mark")
    own = entry.get("origin_class") == GateOrigin.WORKSTATION.value
    result = gate_text(
        "\n".join(texts_of(entry)), origin=GateOrigin.WORKSTATION if own else GateOrigin.JOB
    )
    found = result.refused or result.private_rules or any(getattr(result, m) for m in MARKS)
    if found or not result.public_allowed:
        raise _Misfit("gate")
    if not entry_repositories(entry) <= frozenset(public):
        raise _Misfit("scope")


def publish_rule(entry: Mapping[str, Any], public: Collection[str]) -> str:
    """The rule that keeps `entry` out of public output, by the checks of the writer, or an empty
    text when a `publish` of the entry fits. `public` holds the repositories that are public."""
    try:
        _check_public(entry, public)
    except _Misfit as misfit:
        return misfit.rule
    return ""


def _held_entry(
    read: Callable[..., Any], scope: str, name: str, missing: str = "missing"
) -> dict[str, Any]:
    """The entry `name` of `scope`. An entry that is not there, or that has a schema that this
    release does not read, gives the rule `missing`."""
    entry = _json(read("HGET", entries_key(scope), name)) if name else None
    schema = (entry or {}).get("schema")
    if entry is None or not isinstance(schema, int) or schema > SCHEMA:
        raise _Misfit(missing)
    return entry


def _judged_entry(
    read: Callable[..., Any], scope: str, name: str, rev: str, missing: str, changed: str
) -> dict[str, Any]:
    """The entry `name` of `scope` while it holds the text of `rev`. An entry that `_held_entry`
    does not give has the rule `missing`, and another text gives `changed`."""
    entry = _held_entry(read, scope, name, missing)
    if not rev or entry.get("rev") != rev:
        raise _Misfit(changed)
    return entry


def _ended_or_active(
    entry: Mapping[str, Any], op: str, other: str, now: datetime
) -> dict[str, Any]:
    """`entry` after a verdict of the lifecycle. An end keeps each other field, so a restore gives
    back the entry from before it."""
    if entry.get("state", "active") not in _FROM_STATES[op]:
        raise _Misfit("state")
    fields: dict[str, Any] = {"updated_at": _now_text(now)}
    if op in _END_STATES:
        fields |= {"state": _END_STATES[op], "invalid_at": _now_text(now)}
        return dict(entry) | fields | ({"superseded_by": other} if op == "supersede" else {})
    fields["state"] = "active"
    if op == "restore":
        return _without(entry, *_END_FIELDS) | fields
    fields["last_confirmed_at"] = _now_text(now)
    days = REVIEW_DAYS.get(str(entry.get("kind")))
    if days is not None:
        fields["review_by"] = _now_text(now + timedelta(days=days))
    return _without(entry, *_END_FIELDS, "review_by") | fields


def _labelled_pair(pair: Mapping[str, Mapping[str, Any]], label: str) -> dict[str, dict[str, Any]]:
    """Both entries of `pair` with the id of the other one in `label`, and out of the other label.
    The verdict does not fit when the first one ended, when both hold the label, or when a list
    has no room."""
    first, second = pair
    if pair[first].get("state", "active") != "active":
        raise _Misfit("state")
    if all(
        other in pair[name].get(label, ()) for name, other in ((first, second), (second, first))
    ):
        raise _Misfit("labelled")
    labelled: dict[str, dict[str, Any]] = {}
    for name, other in ((first, second), (second, first)):
        entry = dict(pair[name])
        for held in _PAIR_LABELS.values():
            ids = [ident for ident in entry.get(held, ()) if ident != other]
            if held == label:
                ids.append(other)
            if len(ids) > _MAX_LABELS:
                raise _Misfit("labels")
            if ids or held in entry:
                entry[held] = ids
        labelled[name] = entry
    return labelled


def _judge(
    read: Callable[..., Any],
    pending: Mapping[str, Any],
    moment: datetime,
    public: Collection[str],
) -> dict[str, dict[str, Any]]:
    """The records that the verdict `pending` changes, by identifier, from the entries that the
    store holds now. A verdict that does not fit raises `_Misfit`."""
    scope, name, op = pending["scope"], pending["identifier"], pending["op"]
    other = str(pending.get("other", ""))
    entry = _judged_entry(read, scope, name, pending.get("target_rev", ""), "missing", "changed")
    if op in DECISION_PROTECTED_OPS and entry.get("kind") == "decision":
        raise _Misfit("decision")
    if op in _APPROVALS:
        if entry.get("state", "active") != "active":
            raise _Misfit("state")
        if entry.get("review_state") != "pending_review":
            raise _Misfit("reviewed")
        if op == "publish":
            _check_public(entry, public)
        review_state, visibility = _APPROVALS[op]
        return {name: entry | {"review_state": review_state, "visibility": visibility}}
    if op in _PAIR_LABELS or op == "supersede":
        if other == name:
            raise _Misfit("other")
        second = _judged_entry(read, scope, other, pending.get("other_rev", ""), "other", "other")
        if second.get("state", "active") != "active":
            raise _Misfit("other")
        if op in _PAIR_LABELS:
            return _labelled_pair({name: entry, other: second}, _PAIR_LABELS[op])
    return {name: _ended_or_active(entry, op, other, moment)}


def _deleted(
    read: Callable[..., Any], pending: Mapping[str, Any], moment: datetime
) -> dict[str, dict[str, Any]]:
    """The entry of a deleted note: retired and private, in each state that it had. The hygiene
    step takes it out of the store later, and a curator can restore it before that. Only the client
    that wrote the entry ends it."""
    name, now = pending["identifier"], _now_text(moment)
    entry = _held_entry(read, pending["scope"], name)
    if client_of(entry) != client_of(pending):
        raise _Misfit("rights")
    if entry.get("ended_by") == TOMBSTONE:
        raise _Misfit("state")
    ended = {"state": "retired", "visibility": "private", "ended_by": TOMBSTONE}
    return {name: entry | ended | {"invalid_at": now, "updated_at": now}}


def _recorded(read: Callable[..., Any], pending: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    """The decision entry with the docs line that records it. Its text, rev and dates stay, so a
    push of the note finds it unchanged. A link of a private place keeps the entry private. The
    form of the link is checked again, because `propose` is not the only writer of a pending hash."""
    name = pending["identifier"]
    entry = _held_entry(read, pending["scope"], name)
    if client_of(entry) != client_of(pending):
        raise _Misfit("rights")
    if entry.get("kind") != "decision":
        raise _Misfit("kind")
    link = _record_link(pending.get("sources"))
    if link is None:
        raise _Misfit("link")
    hidden = {"visibility": "private", "gate_private": True} if pending.get("gate_private") else {}
    return {name: entry | hidden | {"recorded_in": link}}


def _tombstone_deny(read: Callable[..., Any], scope: str, name: str) -> list[tuple[Any, ...]]:
    """The command that writes the deny of a tombstone, or none when the hash holds a deny that
    refuses each rev."""
    held = _json(read("HGET", deny_key(scope), name)) or {}
    if held.get("reason") in ("wrong", "purged"):
        return []
    return [_deny_command(scope, name, TOMBSTONE, "")]


def _write_verdict(
    client: ValkeyClient, pending: Mapping[str, Any], moment: datetime, public: Collection[str]
) -> WriteOutcome:
    """One verdict, tombstone or record in one `WATCH`/`MULTI`: the fields of the entries that it
    changes, the delete of its pending field and the deny of a tombstone. One that does not fit its
    entry writes nothing."""
    scope, pid, is_tombstone = pending["scope"], pending["id"], pending["op"] == TOMBSTONE
    hash_key = entries_key(scope)
    wait_key = pending_key(GateOrigin(pending["origin_class"]), scope)
    keys = [hash_key, wait_key, *([deny_key(scope)] if is_tombstone else [])]
    outcome = [WriteOutcome(pid, "skipped")]

    def decide(read: Callable[..., Any]) -> list[tuple[Any, ...]]:
        outcome[0] = WriteOutcome(pid, "skipped")
        if not read("HEXISTS", wait_key, pid):
            return []
        try:
            if is_tombstone:
                records = _deleted(read, pending, moment)
                denies = _tombstone_deny(read, scope, pending["identifier"])
            elif pending["op"] == RECORD:
                records, denies = _recorded(read, pending), []
            else:
                records, denies = _judge(read, pending, moment, public), []
        except _Misfit as misfit:
            outcome[0] = WriteOutcome(pid, "refused", misfit.rule)
            return []
        outcome[0] = WriteOutcome(pid, "written")
        fields = [(name, json.dumps(entry, sort_keys=True)) for name, entry in records.items()]
        written = ("HSET", hash_key, *(part for f in fields for part in f))
        return [written, ("HDEL", wait_key, pid), *denies]

    _transact(client, keys, decide, lambda: outcome[0].status == "written")
    return outcome[0]


def _check_writable(pending: Mapping[str, Any]) -> None:
    """The writer takes `add`, `update`, a verdict of the curator, and a tombstone and a record of a
    workstation. A verdict that ends a decision entry raises, and so does any other op."""
    op, origin = pending["op"], pending["origin_class"]
    verdict = op in VERDICT_OPS and origin == GateOrigin.CURATOR.value
    own = op in (TOMBSTONE, RECORD) and origin == GateOrigin.WORKSTATION.value
    if op not in CONTENT_OPS and not (verdict or own):
        raise BrainStoreError(f"The brain writer does not apply the op {op}")
    if op in DECISION_PROTECTED_OPS and pending.get("kind") == "decision":
        raise BrainStoreError(f"The brain writer does not apply the op {op} to a decision entry")


def write_entries(
    proposals: Sequence[Mapping[str, Any]],
    *,
    now: datetime | None = None,
    snapshot: Mapping[str, Mapping[str, Any]] | None = None,
    public_repositories: Collection[str] = (),
) -> tuple[WriteOutcome, ...]:
    """Write each pending proposal as an entry, and give the outcome of each.

    This is the one writer of durable entries. Only the accept step and the restore call it. A
    proposal whose pending field is gone is skipped. An op other than `add`, `update`, a verdict of
    the curator, and a tombstone or a record of a workstation raises. After the batch of a scope,
    one `HINCRBY brain-rev <scope> 1` tells the readers that the scope changed.

    `public_repositories` holds the casefolded repositories that the caller knows as public. A
    `publish` of an entry that names another repository is refused, so a caller that names none
    makes no entry public.

    `snapshot` holds the records of a restore by identifier. The entry is then the record of the
    snapshot as it is, with its state and its dates, and no field of the old record stays (#11537).
    The accept step never gives it, so a proposal sets no lifecycle field.
    """
    moment = now or datetime.now(UTC)
    client, config = store_client(), load_settings().roadmap.brain
    outcomes: list[WriteOutcome] = []
    changed: dict[str, None] = {}
    for pending in proposals:
        _check_writable(pending)
        if pending["op"] not in CONTENT_OPS:
            outcome = _write_verdict(client, pending, moment, public_repositories)
        else:
            restored = None if snapshot is None else snapshot[pending["identifier"]]
            outcome = _write_one(client, config, pending, moment, restored)
        outcomes.append(outcome)
        if outcome.status == "written":
            changed[pending["scope"]] = None
    for scope in changed:
        _send(client, "HINCRBY", rev_key(), scope, 1)
    return tuple(outcomes)


# ── hygiene ───────────────────────────────────────────────────────────────────────────────


def _parse_time(text: Any) -> datetime | None:
    if not isinstance(text, str):
        return None
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def is_due(record: Mapping[str, Any], now: datetime) -> bool:
    """Whether an active entry waits for a check of its claim: its `review_by` is past. A decision
    entry is never due (decision 5 of #9643)."""
    due = _parse_time(record.get("review_by"))
    active = record.get("state") == "active" and record.get("kind") != "decision"
    return active and due is not None and due < now


def _lifecycle(record: Mapping[str, Any], now: datetime) -> str | None:
    """`retire` for an entry stale for 60 days or more, `delete` for an entry retired for 30 days
    or more, None otherwise. A decision entry and a record of a schema that this release does not
    read are left alone."""
    schema = record.get("schema")
    if not isinstance(schema, int) or schema > SCHEMA or record.get("kind") == "decision":
        return None
    if record.get("state") == "stale":
        since = _parse_time(record.get("invalid_at"))
        return "retire" if since and since <= now - timedelta(days=_STALE_DAYS) else None
    if record.get("state") == "retired":
        since = _parse_time(record.get("updated_at"))
        return "delete" if since and since <= now - timedelta(days=_RETIRED_DAYS) else None
    return None


@dataclass(frozen=True)
class ExpireResult:
    """The entries that the lifecycle expiry retired and deleted."""

    retired: int = 0
    deleted: int = 0


def expire_entries(
    client: ValkeyClient, scope: str, now: datetime, *, max_changes: int
) -> ExpireResult:
    """The lifecycle expiry of the entries of `scope`: an entry stale for 60 days becomes
    `retired`, and an entry retired for 30 days is deleted, at most `max_changes` in a call. It
    skips a field that starts `_`, a decision entry and a newer schema. It changes a lifecycle
    state by age only, and writes no content."""
    key, retired, deleted, cursor = entries_key(scope), 0, 0, 0
    while retired + deleted < max_changes:
        try:
            cursor, fields = client.hscan(key, cursor, _SCAN_COUNT)
        except ValkeyError as exc:
            raise BrainStoreError(f"The brain store failed HSCAN: {type(exc).__name__}") from exc
        for name, raw in fields.items():
            record = _json(raw)
            if name.startswith("_") or record is None or _lifecycle(record, now) is None:
                continue
            if retired + deleted >= max_changes:
                break
            done = _expire_one(client, key, name, now)
            retired += done == "retire"
            deleted += done == "delete"
        if cursor == 0:
            break
    return ExpireResult(retired, deleted)


def _expire_one(client: ValkeyClient, key: str, name: str, now: datetime) -> str | None:
    """Apply the lifecycle to one field in a `WATCH`, deciding again on the value that it holds."""
    verdict: list[str | None] = [None]

    def decide(held: bytes | None) -> list[tuple[Any, ...]]:
        record = _json(held)
        verdict[0] = None if record is None else _lifecycle(record, now)
        if record is None or verdict[0] is None:
            return []
        if verdict[0] == "delete":
            return [("HDEL", key, name)]
        record |= {"state": "retired", "updated_at": _now_text(now)}
        return [("HSET", key, name, json.dumps(record, sort_keys=True))]

    try:
        written = client.watch_and_write(key, name, decide)
    except ValkeyError as exc:
        raise BrainStoreError(f"The brain store failed MULTI: {type(exc).__name__}") from exc
    return verdict[0] if written else None


def write_canary(client: ValkeyClient, now: datetime) -> None:
    """Write the field `_canary` of the hash of the owner scope, with the schema and the time. A
    restore test reads it. The expiry and each reader leave a field that starts `_` alone."""
    payload = json.dumps({"schema": PLAIN_SCHEMA, "at": _now_text(now)})
    _send(client, "HSET", entries_key(OWNER_SCOPE), "_canary", payload)


__all__ = [
    "CONTENT_OPS",
    "CURATOR_CALLER",
    "DECISION_PROTECTED_OPS",
    "ID_RE",
    "KINDS",
    "MARKS",
    "MAX_LINKS",
    "OPS",
    "OWNER_SCOPE",
    "PLAIN_SCHEMA",
    "REVIEW_DAYS",
    "SCHEMA",
    "VERDICT_OPS",
    "WORKSTATION_CALLER",
    "WORKSTATION_CLIENT",
    "Adapter",
    "Caller",
    "ExpireResult",
    "Harness",
    "Note",
    "ProposalRequest",
    "ProposeResult",
    "RequestCheck",
    "WriteOutcome",
    "check_links",
    "check_request",
    "check_store",
    "deny_key",
    "end_pending",
    "entries_at_cap",
    "entries_key",
    "entries_of",
    "entry_of",
    "entry_repositories",
    "expire_entries",
    "h16",
    "holds_text",
    "known_scopes",
    "measure_hashes",
    "note_identifier",
    "pending_key",
    "propose",
    "record_deny",
    "request_rev",
    "rev_key",
    "rev_of",
    "scope_key",
    "settle_job",
    "source_links",
    "store_client",
    "write_canary",
    "write_entries",
]
