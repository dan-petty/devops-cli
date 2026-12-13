"""The proposal queue of the project brain in `valkey-roadmap` (#4671, ADR 0072 item 3).

The brain index (`devops_cli.roadmap.brain_index`) holds the findings of the alternatives check.
An agent that finds a cross-item insight, a tool decision or a checked reference implementation
records it here instead of in the index: the brain keeps one writer, the accept step of its
upkeep.

| Key | Type | Holds | Ends |
| :--- | :--- | :--- | :--- |
| `roadmap:v1:brain-proposal:<owner>/<name>:<h16>` | hash | a proposal and its state | TTL 45 days |
| `roadmap:v1:brain-insight:<owner>/<name>:<h16>` | hash | the durable copy of an accepted proposal | TTL 45 days |
| `roadmap:v1:brain-events:<owner>/<name>` | stream | one entry for each decision | TTL 45 days |

`<h16>` is 16 hex characters of the hash of the scope, the author, the time and the title of the
proposal. `RepoRef` builds each key, so a scan of one repository finds no key of another.

**A write is a pending proposal.** `propose_entry` refuses a title or a body that `mask_secrets`
changes, and it writes no key for it: the project's detector is the one pattern list. A proposal
that the store holds stays as it is, so a repeated add of the same text keeps the first one.

**One decision, one transaction.** `accept_proposals` reads the pending proposals of the
repository and decides each one. A proposal with no source link, or with a secret, is refused; a
proposal with a source link is accepted and gets its durable insight. The transaction watches the
`state` of the proposal, so a decision that another writer made first stays. It writes the state
and the reason on the proposal hash and one `brain-events` entry with the reason, which is the
audit trail of the brain.

**Fail soft.** Each command goes through the breaker of the tier (ADR 0071 item 3). While the
store does not answer, a read gives None, with no error. A write also gives None, with no error,
until #9691. ADR 0072 item 3 makes a failed write an error to the writer, and #9691 moves this
queue to that rule.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from enum import StrEnum
from itertools import chain
from typing import TYPE_CHECKING, Any, Final

from devops_cli.config.constants import (
    CONST_ROADMAP_BRAIN_EVENTS_MAX_ENTRIES,
    CONST_ROADMAP_BRAIN_INDEX_TTL_SECONDS,
)
from devops_cli.github.repo_ref import RepoRef
from devops_cli.security.sanitizer import mask_secrets
from devops_cli.valkey.cache import roadmap_state_tier

if TYPE_CHECKING:
    from devops_cli.valkey.cache import ValkeyCacheTier

SCHEMA: Final[str] = "1"
_KIND_PROPOSAL: Final[str] = "brain-proposal"
_KIND_INSIGHT: Final[str] = "brain-insight"
_KIND_EVENTS: Final[str] = "brain-events"
# The reason that the accept step writes for each decision.
_REASON_NO_SOURCE: Final[str] = "the proposal holds no source link"
_REASON_SECRET: Final[str] = "the proposal holds a secret"
_REASON_SOURCED: Final[str] = "the proposal holds a source link"
_KEY_ID_CHARS: Final[int] = 16
_SCAN_COUNT: Final[int] = 500
Command = tuple[Any, ...]


class ProposalState(StrEnum):
    """Where a proposal is: `PENDING` until the accept step decides it, and then `ACCEPTED`, with
    its durable insight, or `REFUSED`, with the reason in `brain-events`."""

    PENDING = "pending"
    ACCEPTED = "accepted"
    REFUSED = "refused"


@dataclass(frozen=True)
class BrainProposal:
    """One proposal of the brain: its text, its author and the time of the write, the links that
    it cites, the repository scope that it belongs to, and its state with the reason of a
    refusal. `id` names its key, and it is empty before the store gives one."""

    title: str
    body: str
    author: str
    created_at: datetime
    sources: tuple[str, ...] = ()
    scope: str = ""
    state: ProposalState = ProposalState.PENDING
    reason: str = ""
    id: str = ""

    def value(self) -> dict[str, Any]:
        """The proposal as the JSON of a command holds it."""
        return {
            "id": self.id,
            "title": self.title,
            "body": self.body,
            "author": self.author,
            "created_at": self.created_at.isoformat(),
            "sources": list(self.sources),
            "scope": self.scope,
            "state": self.state.value,
            "reason": self.reason,
        }


@dataclass(frozen=True)
class ProposalDecision:
    """What a write or a decision gave: the proposal with its state, the state, and the reason that
    the audit trail holds. A write that the store did not take gives no decision."""

    proposal: BrainProposal
    state: ProposalState
    reason: str

    def value(self) -> dict[str, Any]:
        """The decision as the JSON of a command holds it."""
        return {
            "proposal": self.proposal.value(),
            "state": self.state.value,
            "reason": self.reason,
        }


def _key(repo: RepoRef, kind: str, ident: str = "") -> str:
    """The key of `kind` in `repo`, with `ident` when it names one entry."""
    return repo.valkey_key(kind, ident) if ident else repo.valkey_key(kind)


def _hash_write(key: str, fields: Mapping[str, str]) -> list[Command]:
    """The two commands that write the hash at `key` whole and set its TTL."""
    return [
        ("HSET", key, *chain.from_iterable(fields.items())),
        ("EXPIRE", key, CONST_ROADMAP_BRAIN_INDEX_TTL_SECONDS),
    ]


def _time(text: str | None) -> datetime | None:
    """The time that `text` gives, a time with no zone as UTC; None when it gives none."""
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def _fields(tier: ValkeyCacheTier, key: str) -> dict[str, str] | None:
    """Each field of the hash at `key` as text, none for a key that the store does not hold; None
    when the store does not answer."""
    found: dict[str, bytes] = {}
    cursor = 0
    while True:
        step = tier.hscan(key, cursor, _SCAN_COUNT)
        if step is None:
            return None
        cursor, fields = step
        found |= fields
        if cursor == 0:
            return {name: value.decode("utf-8", "replace") for name, value in found.items()}


def _keys(tier: ValkeyCacheTier, pattern: str) -> list[str] | None:
    """Each key that `pattern` matches, in order; None when the store does not answer."""
    found: set[str] = set()
    cursor = 0
    while True:
        step = tier.scan(cursor, pattern, _SCAN_COUNT)
        if step is None:
            return None
        cursor, keys = step
        found.update(keys)
        if cursor == 0:
            return sorted(found)


def _proposal_id(proposal: BrainProposal) -> str:
    """The id of `proposal`: 16 hex characters of the hash of its scope, its author, its time and
    its title, so the same text of the same author gives the same key."""
    text = "\x00".join(
        (proposal.scope, proposal.author, proposal.created_at.isoformat(), proposal.title)
    )
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:_KEY_ID_CHARS]


def _proposal_fields(proposal: BrainProposal) -> dict[str, str]:
    """Each field of the hash of `proposal`."""
    return {
        "schema": SCHEMA,
        "id": proposal.id,
        "title": proposal.title,
        "body": proposal.body,
        "author": proposal.author,
        "created_at": proposal.created_at.isoformat(),
        "sources": " ".join(proposal.sources),
        "scope": proposal.scope,
        "state": proposal.state.value,
        "reason": proposal.reason,
    }


def _insight_fields(proposal: BrainProposal, now: datetime) -> dict[str, str]:
    """Each field of the durable copy of the accepted `proposal`."""
    return {
        "schema": SCHEMA,
        "id": proposal.id,
        "title": proposal.title,
        "body": proposal.body,
        "author": proposal.author,
        "created_at": proposal.created_at.isoformat(),
        "sources": " ".join(proposal.sources),
        "scope": proposal.scope,
        "decided_at": now.isoformat(),
    }


def _proposal(fields: Mapping[str, str], ident: str) -> BrainProposal | None:
    """The proposal that the fields of its hash give; None for a hash of another schema, or with a
    state or a time of a wrong form."""
    created_at = _time(fields.get("created_at"))
    if fields.get("schema") != SCHEMA or created_at is None:
        return None
    try:
        state = ProposalState(fields.get("state", ""))
    except ValueError:
        return None
    return BrainProposal(
        title=fields.get("title", ""),
        body=fields.get("body", ""),
        author=fields.get("author", ""),
        created_at=created_at,
        sources=tuple(fields.get("sources", "").split()),
        scope=fields.get("scope", ""),
        state=state,
        reason=fields.get("reason", ""),
        id=fields.get("id", ident),
    )


def _secret_refusal(proposal: BrainProposal) -> str | None:
    """The reason that the text of `proposal` holds a secret; None when it holds none."""
    if (
        mask_secrets(proposal.title) != proposal.title
        or mask_secrets(proposal.body) != proposal.body
    ):
        return _REASON_SECRET
    return None


def _reason(proposal: BrainProposal) -> str:
    """The reason of the decision of `proposal`: a proposal with no source link, or with a secret,
    is refused, and one with a source link is accepted."""
    if not proposal.sources:
        return _REASON_NO_SOURCE
    if _secret_refusal(proposal) is not None:
        return _REASON_SECRET
    return _REASON_SOURCED


def propose_entry(repo: str, proposal: BrainProposal) -> ProposalDecision | None:
    """Write `proposal` as a pending proposal of `repo`; None when the store does not answer.

    A title or a body that `mask_secrets` changes names a secret: the decision is `refused` and
    the store gets no key. A proposal of the same id that the store holds stays as it is, so a
    repeated write keeps the first one and its state.
    """
    refusal = _secret_refusal(proposal)
    if refusal is not None:
        return ProposalDecision(proposal, ProposalState.REFUSED, refusal)
    tier = roadmap_state_tier()
    if tier is None:
        return None
    target = RepoRef(repo)
    stored = replace(proposal, scope=proposal.scope or repo, state=ProposalState.PENDING, reason="")
    stored = replace(stored, id=_proposal_id(stored))
    key = _key(target, _KIND_PROPOSAL, stored.id)
    written = tier.watch_and_write(
        key,
        "state",
        lambda held: [] if held is not None else _hash_write(key, _proposal_fields(stored)),
    )
    if written is None:
        return None
    fields = _fields(tier, key)
    held = None if fields is None else _proposal(fields, stored.id)
    if fields is None:
        return None
    kept = stored if held is None else held
    return ProposalDecision(kept, kept.state, kept.reason)


def pending_proposals(repo: str) -> tuple[BrainProposal, ...] | None:
    """The pending proposals of `repo`, the oldest first; None when the store does not answer."""
    tier = roadmap_state_tier()
    if tier is None:
        return None
    target = RepoRef(repo)
    keys = _keys(tier, f"{_key(target, _KIND_PROPOSAL)}:*")
    if keys is None:
        return None
    found: list[BrainProposal] = []
    for key in keys:
        fields = _fields(tier, key)
        if fields is None:
            return None
        proposal = _proposal(fields, key.rpartition(":")[2])
        if proposal is not None and proposal.state is ProposalState.PENDING:
            found.append(proposal)
    found.sort(key=lambda proposal: (proposal.created_at, proposal.id))
    return tuple(found)


def _commands(
    repo: RepoRef, proposal: BrainProposal, held: bytes | None, now: datetime
) -> list[Command]:
    """The commands of the decision of `proposal`: the state and the reason on its hash, the
    durable insight of an accepted proposal, and the entry of the audit stream; none when the
    store holds a proposal that another writer decided."""
    if held is not None and held.decode("utf-8", "replace") != ProposalState.PENDING.value:
        return []
    key = _key(repo, _KIND_PROPOSAL, proposal.id)
    fields = {
        "state": proposal.state.value,
        "reason": proposal.reason,
        "decided_at": now.isoformat(),
    }
    commands = _hash_write(key, fields)
    if proposal.state is ProposalState.ACCEPTED:
        commands += _hash_write(
            _key(repo, _KIND_INSIGHT, proposal.id), _insight_fields(proposal, now)
        )
    events = _key(repo, _KIND_EVENTS)
    entry = {
        "proposal": proposal.id,
        "state": proposal.state.value,
        "reason": proposal.reason,
        "scope": proposal.scope,
        "decided_at": now.isoformat(),
    }
    bound = ("MAXLEN", "~", CONST_ROADMAP_BRAIN_EVENTS_MAX_ENTRIES, "*")
    commands += [
        ("XADD", events, *bound, *chain.from_iterable(entry.items())),
        ("EXPIRE", events, CONST_ROADMAP_BRAIN_INDEX_TTL_SECONDS),
    ]
    return commands


def _decide(
    tier: ValkeyCacheTier, repo: RepoRef, proposal: BrainProposal, now: datetime
) -> tuple[ProposalDecision | None, bool]:
    """The decision of `proposal`, and whether the store answered. The decision is None when
    another writer decided the proposal first."""
    reason = _reason(proposal)
    state = ProposalState.REFUSED if reason != _REASON_SOURCED else ProposalState.ACCEPTED
    decided = replace(proposal, state=state, reason=reason)
    key = _key(repo, _KIND_PROPOSAL, proposal.id)
    written = tier.watch_and_write(key, "state", lambda held: _commands(repo, decided, held, now))
    if written is None:
        return (None, False)
    if not written:
        return (None, True)
    return (ProposalDecision(decided, state, reason), True)


def accept_proposals(repo: str, now: datetime) -> tuple[ProposalDecision, ...] | None:
    """Decide each pending proposal of `repo`, and write the reason of each decision to the audit
    trail of the brain; None when the store does not answer. A proposal that another writer
    decided first is left out of the result."""
    pending = pending_proposals(repo)
    if pending is None:
        return None
    tier = roadmap_state_tier()
    if tier is None:
        return None
    target = RepoRef(repo)
    decided: list[ProposalDecision] = []
    for proposal in pending:
        decision, answered = _decide(tier, target, proposal, now)
        if not answered:
            return None
        if decision is not None:
            decided.append(decision)
    return tuple(decided)


__all__ = [
    "BrainProposal",
    "ProposalDecision",
    "ProposalState",
    "accept_proposals",
    "pending_proposals",
    "propose_entry",
]
