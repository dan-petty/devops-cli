"""The accept step of the project brain in `valkey-roadmap` (#4671, #9691, #11728, ADR 0072 item 3).

An agent that finds a cross-item insight, a tool decision or a checked reference implementation
sends it through `propose` (`devops_cli.roadmap.brain_store`), which writes a pending proposal
and never a durable entry. This module is the other half: `accept_proposals` reads the pending
proposals of a scope and decides each one. It is the only caller of the writer function
`write_entries` and of `record_deny`, so the brain keeps one writer.

| Key | Type | Holds | Ends |
| :--- | :--- | :--- | :--- |
| `roadmap:v1:brain-pending-ws\\|curator[:<owner>/<name>]` | hash | pending proposals, one field for each id | field TTL 45 days |
| `roadmap:v1:brain-entries[:<owner>/<name>]` | hash | durable entries, one field for each entry id | no TTL |

**One decision, one transaction.** An `add` or `update` proposal with no source is refused. Any other
is accepted: its links get the checks of `check_links`, and the writer function writes the entry in
one `WATCH`/`MULTI` that also deletes the pending field. A refusal deletes the pending field and
gives the reason. A proposal that does not fit its scope gets a deny of the reason `capacity` for its
rev, so the same text does not come back until it changes.

**A verdict of the curator** (`brain_store.VERDICT_OPS`) goes to the same writer function, which
applies it only to the text that it judged. A verdict that does not fit its entry is refused with
the rule of the writer. For a `publish`, the accept step asks GitHub for the visibility of each
repository that the entry names, and an unknown visibility counts as private. Each other op that
`propose` takes waits in its pending hash: the op `merge`, and the feedback ops of a workstation.
One that `propose` does not take is refused too.

**A tombstone goes first.** It is the op of a client that deleted its note (#11736). The accept step
decides the tombstones of a scope before each other proposal, so no full scope delays one. The
writer retires the entry and makes it private. A proposal of the curator that waits for the same
entry was made before its end, so it is refused.

**The verdicts go before the texts.** The rev of a text with no note does not cover its title, so
two texts can bring the judged body back with a title that the curator did not read. So a run decides
each waiting verdict before it writes a text. A run that a failure of the store ends early then
leaves no verdict for the texts that it wrote (#11930).

**A record names the docs line of a decision.** It is the op of a client that found its claim on
GitHub (#11855). It passes the checks of a proposal with a text, and the writer sets `recorded_in`
of the entry and changes no text.

**Each proposal passes the checks of `propose` again.** The store user of the endpoint can write the
pending hashes of the workstations, so `propose` is not their only writer. A record that breaks a
limit, a right or the gate of `propose` is refused with the rule that `propose` gives (#11905). The
entry gets the rev of the text, and not the one that the record claims. A text that the entry holds
is refused too (#11930).

**A damaged record stays where it is.** A record with a field that `propose` does not write in this
form (`devops_cli.roadmap.brain_pending`) gets no decision, counts as none and stops no other
proposal (#11885). Each run writes one `brain_left_out` log line that names the field and holds no
text of the record. A run in mode `on` gives its field the end of a proposal, 45 days, unless it
ends before that.

**A plan writes nothing.** `plan_proposals` gives the same verdict, support and reason for each
pending `add`, `update` and `tombstone` proposal, and for each other op that a check refuses. It
writes no entry, no pending field and no event.
It writes one `brain_plan` log line with ids for each tombstone. The daily run writes the planned
fields into the pending record with `HSETEX ... KEEPTTL`.

**A failed write is an error.** A store that does not answer raises `BrainStoreError` (ADR 0072
item 3). The decision of a proposal that another writer took first is left out of the result.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from functools import cached_property
from typing import Any, Final

from devops_cli.config.settings import load_settings
from devops_cli.exceptions.roadmap import BrainStoreError
from devops_cli.exceptions.valkey import ValkeyError
from devops_cli.github.repo_ref import repo_ref_or_none
from devops_cli.roadmap import brain_store
from devops_cli.roadmap.brain_gate import GateOrigin
from devops_cli.roadmap.brain_pending import (
    PendingField,
    PendingRecord,
    check_record,
    read_field,
    shown_id,
)
from devops_cli.roadmap.stores.listing_shared import repository_visibility
from devops_cli.roadmap.stores.visibility import Visibility
from devops_cli.telemetry.instruments import BRAIN_PROPOSALS_TOTAL, emit
from devops_cli.valkey.client import ValkeyClient

logger = logging.getLogger("devops_cli.roadmap.brain")

# The reason that the accept step gives for each decision.
_REASON_NO_SOURCE: Final[str] = "the proposal names no source"
_REASON_SOURCED: Final[str] = "the proposal names a source"
_REASON_MISSING: Final[str] = "the entry that the proposal updates does not exist"
_REASON_HELD: Final[str] = "the entry holds this text"
_REASON_CAPACITY: Final[str] = "the scope holds no room for the entry"
_REASON_VERDICT: Final[str] = "the verdict fits its entry"
_REASON_MISFIT: Final[str] = "the verdict does not fit its entry"
_REASON_DELETED: Final[str] = "the client deleted its note"
_REASON_NO_NOTE: Final[str] = "the client has no such entry"
_REASON_RECORDED: Final[str] = "a docs line records the decision"
_REASON_NO_RECORD: Final[str] = "the entry takes no docs line"
# The reasons of an op with no text: the one of a write, and the one of an op that does not fit.
_OP_REASONS: Final[Mapping[str, tuple[str, str]]] = {
    brain_store.TOMBSTONE: (_REASON_DELETED, _REASON_NO_NOTE),
    brain_store.RECORD: (_REASON_RECORDED, _REASON_NO_RECORD),
}
PROPOSAL_OUTCOMES: Final[tuple[str, ...]] = (
    "accepted",
    "refused_no_source",
    "refused_gate",
    "refused_cap",
    "refused_verdict",
    "planned_accept",
    "planned_refuse",
    "planned_refused_cap",
)
"""The `outcome` values of `devops_cli_brain_proposals_total`, a closed set: 5 of mode `on` and
3 of mode `plan` (#9640). A brain command starts each at zero (#10779)."""
_SCAN_COUNT: Final[int] = 500
# The pending hashes that this step decides. The review decides the proposals of jobs (#11863).
_ACCEPTED_ORIGINS: Final = (GateOrigin.WORKSTATION, GateOrigin.CURATOR)


class ProposalState(StrEnum):
    """What the accept step decided: `ACCEPTED`, with its durable entry, or `REFUSED`, with the
    reason that the decision holds."""

    ACCEPTED = "accepted"
    REFUSED = "refused"


@dataclass(frozen=True)
class PendingProposal:
    """One pending proposal as the accept step reads it: the ids, the op and the kind, the text,
    the author, the time of the write, the links that it cites, the whole record and its checked
    fields."""

    id: str
    identifier: str
    rev: str
    op: str
    kind: str
    title: str
    body: str
    scope: str
    author: str
    created_at: datetime
    sources: tuple[str, ...]
    origin: GateOrigin
    record: Mapping[str, Any]
    held: PendingRecord

    @cached_property
    def check(self) -> brain_store.RequestCheck:
        """What the checks of `propose` give for the waiting record."""
        return check_record(self.held)

    def value(self) -> dict[str, Any]:
        """The proposal as the JSON of a command holds it: its ids and its metadata, and never its
        text, because a proposal that the gate refuses holds the value that it refused. A text in
        the place of an id or of a kind gives an empty one, and so does the author of a proposal
        that breaks a check. A text in the place of an op gives `unknown`."""
        return {
            "id": self.id,
            "identifier": shown_id(self.identifier),
            "op": self.op if self.op in brain_store.OPS else "unknown",
            "kind": self.kind if self.kind in brain_store.KINDS else "",
            "scope": self.scope,
            "author": "" if self.check.rule else self.author,
            "created_at": self.created_at.isoformat(),
            "origin_class": self.origin.value,
        }


@dataclass(frozen=True)
class ProposalDecision:
    """What the accept step decided for one proposal: the proposal, the state and the reason."""

    proposal: PendingProposal
    state: ProposalState
    reason: str

    def value(self) -> dict[str, Any]:
        """The decision as the JSON of a command holds it."""
        return {
            "proposal": self.proposal.value(),
            "state": self.state.value,
            "reason": self.reason,
        }


@dataclass(frozen=True)
class PlannedProposal:
    """What a plan run would decide for one proposal: `accept` or `refuse`, the support count and
    the reason, with the proposal and its rev. A plan writes no entry."""

    proposal: PendingProposal
    verdict: str
    support: int
    reason: str

    @property
    def outcome(self) -> str:
        """The `devops_cli_brain_proposals_total` outcome of this planned decision."""
        if self.verdict == "accept":
            return "planned_accept"
        if self.reason == _REASON_CAPACITY:
            return "planned_refused_cap"
        return "planned_refuse"

    def fields(self, moment: datetime) -> dict[str, Any]:
        """The planned fields that the pending record holds after a plan run."""
        return {
            "planned_at": moment.astimezone(UTC).isoformat(),
            "planned_verdict": self.verdict,
            "planned_support": self.support,
            "planned_rev": self.proposal.rev,
        }


def _proposal(found: PendingField, origin: GateOrigin) -> PendingProposal | None:
    """The proposal that a field of a pending hash gives. None for a record that the accept step
    leaves alone: a damaged one, and one of a newer schema, which a newer release can read."""
    held = found.held
    if held is None or found.is_newer:
        return None
    return PendingProposal(
        id=held.id,
        identifier=held.identifier,
        rev=held.rev,
        op=held.op,
        kind=held.kind,
        title=held.title,
        body=held.body,
        scope=held.scope,
        author=held.author,
        created_at=held.created_at,
        sources=tuple(held.sources),
        origin=origin,
        record=found.record,
        held=held,
    )


def pending_proposals(
    scope: str,
    *,
    client: Any = None,
    origins: Sequence[GateOrigin] = _ACCEPTED_ORIGINS,
    ends_damaged: bool = False,
) -> tuple[PendingProposal, ...]:
    """The pending proposals of `scope` with one of `origins`, the oldest first: with no `origins`
    those that the accept step decides. A damaged record is none, and gets a log line. With
    `ends_damaged`, its field also gets the end of a proposal. A store that does not answer raises
    `BrainStoreError`."""
    client = client or brain_store.store_client()
    found: list[PendingProposal] = []
    for origin in origins:
        key, cursor = brain_store.pending_key(origin, scope), 0
        while True:
            try:
                cursor, fields = client.hscan(key, cursor, _SCAN_COUNT)
            except ValkeyError as exc:
                raise BrainStoreError(
                    f"The brain store failed HSCAN: {type(exc).__name__}"
                ) from exc
            damaged: list[str] = []
            for name, raw in fields.items():
                field = read_field(name, raw, origin, scope)
                if field.is_damaged:
                    _log_left_out(name, origin, scope, field.wrong)
                    damaged.append(name)
                elif (proposal := _proposal(field, origin)) is not None:
                    found.append(proposal)
            if damaged and ends_damaged:
                brain_store.end_pending(origin, scope, damaged)
            if cursor == 0:
                break
    found.sort(key=lambda proposal: (proposal.created_at, proposal.id))
    return tuple(found)


def _refusal(proposal: PendingProposal, deleted: Collection[str] = ()) -> str | None:
    """The reason to refuse `proposal` before any write: a text or a record with no source, the
    rule of `propose` that the waiting record breaks, or a proposal of the curator that names one of
    the `deleted` entries or the end of a decision; None when it can pass."""
    needs_source = proposal.op in brain_store.CONTENT_OPS or _is_record(proposal)
    if needs_source and not proposal.sources:
        return _REASON_NO_SOURCE
    if rule := proposal.check.rule:
        return f"{_REASON_NO_RECORD}: link" if rule == "link" else rule
    if proposal.origin is GateOrigin.CURATOR and proposal.identifier in deleted:
        return f"{_REASON_MISFIT}: deleted"
    if proposal.op in brain_store.DECISION_PROTECTED_OPS and proposal.kind == "decision":
        return f"{_REASON_MISFIT}: decision"
    return None


def _checked_record(proposal: PendingProposal) -> dict[str, Any]:
    """The waiting record as the writer takes it: its rev and its marks are those that the checks
    give, and not those that it claims."""
    check = proposal.check
    checked = {"rev": check.rev, "marks": list(check.marks), "gate_private": check.gate_private}
    return {**proposal.record, **checked}


def _drop(client: ValkeyClient, proposal: PendingProposal) -> None:
    """Delete the pending field of a refused proposal."""
    key = brain_store.pending_key(proposal.origin, proposal.scope)
    try:
        client.hdel(key, proposal.id)
    except ValkeyError as exc:
        raise BrainStoreError(f"The brain store failed HDEL: {type(exc).__name__}") from exc


def _log(decision: ProposalDecision) -> None:
    """One log line of the decision, with ids and the reason only."""
    logger.info(
        json.dumps(
            {
                "event": "brain_accept",
                "id": decision.proposal.id,
                "identifier": shown_id(decision.proposal.identifier),
                "scope": decision.proposal.scope,
                "state": decision.state.value,
                "reason": decision.reason,
            }
        )
    )


def _log_left_out(name: str, origin: GateOrigin, scope: str, field: str) -> None:
    """One log line of a damaged record: its id, its place in the store and the field with no right
    form. An empty `field` means that the value is no record."""
    line = {
        "event": "brain_left_out",
        "id": shown_id(name),
        "origin": origin.value,
        "scope": scope.casefold(),
        "field": field,
    }
    logger.warning(json.dumps(line))


def _planned_outcome(decision: ProposalDecision) -> str:
    """The `devops_cli_brain_proposals_total` outcome of one decision of mode `on`."""
    if decision.state is ProposalState.ACCEPTED:
        return "accepted"
    if decision.reason == _REASON_NO_SOURCE:
        return "refused_no_source"
    if decision.reason == _REASON_CAPACITY:
        return "refused_cap"
    if decision.reason.startswith((_REASON_MISFIT, _REASON_NO_NOTE, _REASON_NO_RECORD)):
        return "refused_verdict"
    return "refused_gate"


def _is_verdict(proposal: PendingProposal) -> bool:
    """Whether `proposal` is a verdict of the curator on an entry."""
    return proposal.origin is GateOrigin.CURATOR and proposal.op in brain_store.VERDICT_OPS


def _is_tombstone(proposal: PendingProposal) -> bool:
    """Whether `proposal` says that its client deleted the note."""
    return proposal.origin is GateOrigin.WORKSTATION and proposal.op == brain_store.TOMBSTONE


def _is_record(proposal: PendingProposal) -> bool:
    """Whether `proposal` names the docs line of a decision."""
    return proposal.origin is GateOrigin.WORKSTATION and proposal.op == brain_store.RECORD


def _waits(proposal: PendingProposal) -> bool:
    """Whether a run decides no op of this kind: the op `merge` and the feedback ops."""
    has_text = proposal.op in brain_store.CONTENT_OPS
    return not (
        has_text or _is_verdict(proposal) or _is_tombstone(proposal) or _is_record(proposal)
    )


def _in_order(scope: str, *, ends_damaged: bool = False) -> list[PendingProposal]:
    """The pending proposals of `scope` as a run decides them: the tombstones, the verdicts, then
    the texts and the records, each the oldest first. No verdict may wait while the run writes a
    text: a run that ends early would leave it to the next one, which cannot see the new title."""
    pending = pending_proposals(scope, ends_damaged=ends_damaged)
    return sorted(pending, key=lambda item: (not _is_tombstone(item), not _is_verdict(item)))


def public_repositories(entry: Mapping[str, Any]) -> frozenset[str]:
    """The repositories that `entry` names and that GitHub reports as public."""
    return frozenset(
        repo
        for repo in brain_store.entry_repositories(entry)
        if repo_ref_or_none(repo) and repository_visibility(repo) is Visibility.PUBLIC
    )


def _public_repositories(client: ValkeyClient, proposal: PendingProposal) -> frozenset[str]:
    """The public repositories of the entry of a `publish`. The writer reads the entry again and
    refuses one that names another repository."""
    if proposal.op != "publish":
        return frozenset()
    entry = brain_store.entry_of(proposal.scope, proposal.identifier, client=client)
    return public_repositories(entry or {})


def _decide(
    proposal: PendingProposal, now: datetime, deleted: Collection[str]
) -> ProposalDecision | None:
    """The decision of one proposal, and its write; None when another writer took the proposal first.
    `deleted` holds the entries that a tombstone of this run ended."""
    client, has_text = brain_store.store_client(), proposal.op in brain_store.CONTENT_OPS
    refusal = _refusal(proposal, deleted)
    if refusal is not None:
        _drop(client, proposal)
        return ProposalDecision(proposal, ProposalState.REFUSED, refusal)
    record = _checked_record(proposal)
    if has_text:
        record["links"] = brain_store.check_links(
            brain_store.source_links(proposal.sources),
            proposal.origin,
            load_settings().roadmap.brain.url_hosts,
        )
    (outcome,) = brain_store.write_entries(
        [record], now=now, public_repositories=_public_repositories(client, proposal)
    )
    applied, misfit = _OP_REASONS.get(proposal.op, (_REASON_VERDICT, _REASON_MISFIT))
    if outcome.status == "written":
        return ProposalDecision(
            proposal, ProposalState.ACCEPTED, _REASON_SOURCED if has_text else applied
        )
    if outcome.status == "refused":
        _drop(client, proposal)
        return ProposalDecision(proposal, ProposalState.REFUSED, f"{misfit}: {outcome.rule}")
    if outcome.status in ("missing", "known"):
        _drop(client, proposal)
        reason = _REASON_MISSING if outcome.status == "missing" else _REASON_HELD
        return ProposalDecision(proposal, ProposalState.REFUSED, reason)
    if outcome.status == "refused_cap":
        _drop(client, proposal)
        brain_store.record_deny(proposal.scope, proposal.identifier, "capacity", record["rev"])
        return ProposalDecision(proposal, ProposalState.REFUSED, _REASON_CAPACITY)
    return None


def accept_proposals(scope: str, now: datetime) -> tuple[ProposalDecision, ...]:
    """Decide each pending `add` and `update` proposal, verdict, tombstone and record of `scope`:
    the tombstones first, then the verdicts, then the others. Write the entry of each accepted one
    through the writer function.

    A proposal that another writer decided first is left out of the result. Another op waits in
    its pending hash when it passes the checks. A store that does not answer raises
    `BrainStoreError`.
    """
    decided: list[ProposalDecision] = []
    deleted: set[str] = set()
    for proposal in _in_order(scope, ends_damaged=True):
        if _waits(proposal) and _refusal(proposal, deleted) is None:
            continue
        decision = _decide(proposal, now, deleted)
        if decision is not None:
            if _is_tombstone(proposal) and decision.state is ProposalState.ACCEPTED:
                deleted.add(proposal.identifier)
            _log(decision)
            emit(BRAIN_PROPOSALS_TOTAL, 1, {"outcome": _planned_outcome(decision)})
            decided.append(decision)
    return tuple(decided)


def _planned_tombstone(
    proposal: PendingProposal, entry: Mapping[str, Any] | None
) -> PlannedProposal:
    """What a run would do with a tombstone: it applies it to an entry of the same client."""
    own = brain_store.client_of(entry) == brain_store.client_of(proposal.record) is not None
    refusal = _refusal(proposal) or (None if own else _REASON_NO_NOTE)
    verdict, reason = ("refuse", refusal) if refusal else ("accept", _REASON_DELETED)
    return PlannedProposal(proposal, verdict, 0, reason)


def deleted_notes(
    scope: str, entries: Mapping[str, Mapping[str, Any]], *, client: Any = None
) -> frozenset[str]:
    """The names of the `entries` of `scope` whose note is deleted: the tombstone of their client
    waits for the accept step. A store that does not answer raises `BrainStoreError`."""
    return frozenset(
        proposal.identifier
        for proposal in pending_proposals(scope, client=client)
        if _is_tombstone(proposal)
        and _planned_tombstone(proposal, entries.get(proposal.identifier)).verdict == "accept"
    )


def _log_planned_tombstone(planned: PlannedProposal) -> None:
    """The log line of a planned tombstone, with ids only."""
    proposal = planned.proposal
    line = {
        "event": "brain_plan",
        "op": proposal.op,
        "id": proposal.id,
        "identifier": shown_id(proposal.identifier),
        "scope": proposal.scope,
        "verdict": planned.verdict,
        "reason": planned.reason,
    }
    logger.info(json.dumps(line))


def _planned_text(
    proposal: PendingProposal, entries: Mapping[str, Mapping[str, Any]], refusal: str | None
) -> PlannedProposal:
    """What a run would do with an `add` or `update` proposal over the `entries` of its scope, or
    with a proposal that has a `refusal`."""
    held = entries.get(proposal.identifier)
    if refusal is None and held is None and proposal.op == "update":
        refusal = _REASON_MISSING
    elif refusal is None and brain_store.holds_text(held, proposal.check.rev):
        refusal = _REASON_HELD
    elif refusal is None and held is None:
        size = len(json.dumps(proposal.record).encode("utf-8"))
        refusal = _REASON_CAPACITY if brain_store.entries_at_cap(proposal.scope, size) else None
    verdict = "accept" if refusal is None else "refuse"
    support = len(set(proposal.sources))
    return PlannedProposal(proposal, verdict, support, refusal or _REASON_SOURCED)


def plan_proposals(scope: str, now: datetime) -> tuple[PlannedProposal, ...]:
    """The planned decision of each pending `add`, `update` and `tombstone` proposal of `scope`, and
    of each other op that a run refuses, in the order of a run: `accept` or `refuse`, the support
    count (the distinct sources) and the reason. It reads the pending hash and the entries hash and
    writes nothing but the log line of a tombstone. `now` is kept for a caller that stamps a plan.

    A store that does not answer raises `BrainStoreError`."""
    _ = now
    planned = _planned(scope, brain_store.entries_of(scope))
    for found in planned:
        if _is_tombstone(found.proposal):
            _log_planned_tombstone(found)
    return planned


def _planned(scope: str, entries: Mapping[str, Mapping[str, Any]]) -> tuple[PlannedProposal, ...]:
    """The decisions of `plan_proposals` over the stored `entries` of `scope`, with no log line."""
    # The entries as they are after each accepted proposal, as far as the next one needs them.
    held, deleted = dict(entries), set[str]()
    planned: list[PlannedProposal] = []
    for proposal in _in_order(scope):
        name = proposal.identifier
        if _is_tombstone(proposal):
            found = _planned_tombstone(proposal, held.get(name))
            after = {**held.get(name, {}), "ended_by": brain_store.TOMBSTONE}
        else:
            refusal = _refusal(proposal, deleted)
            if refusal is None and proposal.op not in brain_store.CONTENT_OPS:
                continue
            found = _planned_text(proposal, held, refusal)
            after = {"rev": proposal.check.rev}
        if found.verdict == "accept":
            held[name] = after
            if _is_tombstone(proposal):
                deleted.add(name)
        planned.append(found)
    return tuple(planned)


def planned_entries(scope: str, now: datetime) -> dict[str, dict[str, Any]]:
    """The entries of `scope` as they are after the planned decisions: each stored entry, and the
    entry of each pending proposal that a plan accepts. The entry of a deleted note is gone. It
    writes nothing."""
    entries = brain_store.entries_of(scope)
    for planned in _planned(scope, entries):
        proposal = planned.proposal
        if planned.verdict == "accept" and _is_tombstone(proposal):
            entries.pop(proposal.identifier, None)
        elif planned.verdict == "accept":
            links = [
                {"ref": ref, "checked": False} for ref in brain_store.source_links(proposal.sources)
            ]
            entries[proposal.identifier] = brain_store.planned_entry(
                {**_checked_record(proposal), "links": links}, entries.get(proposal.identifier), now
            )
    return entries


__all__ = [
    "PROPOSAL_OUTCOMES",
    "PendingProposal",
    "PlannedProposal",
    "ProposalDecision",
    "ProposalState",
    "accept_proposals",
    "deleted_notes",
    "pending_proposals",
    "plan_proposals",
    "planned_entries",
    "public_repositories",
]
