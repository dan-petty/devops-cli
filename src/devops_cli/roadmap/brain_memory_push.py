"""The push of the local memory notes to the brain endpoint (#9696, decisions 4, 6, 7 and 8 of
#9643).

`push_memory` compares the notes of the checkout (`devops_cli.roadmap.brain_memory`) with the ids
that the endpoint gives for this client, and sends what the brain lacks. It keeps no state: a lost
file or a restore of the store needs no repair, because the next push compares again.

**Nothing leaves before each note passed the gate.** The privacy gate of the brain reads each note
with the private rule file of the workstation, and one run of gitleaks reads the rest. A note with a
secret, an email address or a private name stays here. A gate or a gitleaks that cannot run stops
the push.

**The quarantine** gets one line for each note that stays here: the identifier and the rule, and no
text and no name. A push replaces the lines of the push before it. A note that the endpoint refused
for its form waits until its text or the schema of the endpoint changes.

**A note that is gone ends its entry.** The push sends a tombstone for an entry that this command
wrote for the repository, when the folder of its harness was read whole and holds no such note. A
row of an endpoint that names no harness is left alone. A push that would end more than
`MAX_DELETED_SHARE` of the active and waiting entries that one harness has for the repository sends
nothing: a wrong folder looks the same. Only these entries count, because each other entry of the
client would make the limit wider. A second checkout of the repository has other notes and the same
client, so the pushes of the two would end the entries of each other. The rows name no checkout.

A log line holds ids and counts only.
"""

from __future__ import annotations

import json
import logging
import math
import re
import tempfile
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Final

from devops_cli.config.settings import load_settings
from devops_cli.core import clock
from devops_cli.exceptions.roadmap import (
    BrainEndpointError,
    BrainEndpointRecordError,
    BrainMemoryError,
)
from devops_cli.roadmap.brain_contract import SCHEMA_REFUSED, refused_answer
from devops_cli.roadmap.brain_gate import (
    _read_packaged_gitleaks_toml,
    gate_text,
    load_private_rules,
    private_rule_file,
)
from devops_cli.roadmap.brain_memory import (
    KEPT_RULES,
    HeldNote,
    MemoryNote,
    MemoryNotes,
    read_notes,
)
from devops_cli.roadmap.brain_remote import own_ids_and_schema
from devops_cli.roadmap.brain_store import TOMBSTONE, Adapter, ProposalRequest, rev_of
from devops_cli.roadmap.brain_writes import _rewrite, quarantine_file, send_proposal
from devops_cli.security.gitleaks import run_gitleaks_scan
from devops_cli.telemetry.instruments import BRAIN_MEMORY_PUSH_TOTAL, emit

logger = logging.getLogger(__name__)

# The most of the entries of a harness for the repository that one push ends. One can always end.
MAX_DELETED_SHARE: Final = 0.10
_SHOWN_IDS: Final = 20
_PENDING: Final = "pending"
_RETIRED: Final = "retired"
# The rules of a refusal of the endpoint that a change of the text or of the endpoint can clear.
_FORM_RULES: Final = frozenset({SCHEMA_REFUSED, "refused:http_413"})
# The answers of a store that takes no more from this client for now, so the rest waits.
_FULL: Final = ("refused_cap", "store full", "refused:version")
_LIMIT: Final = "the limit of {seconds:g} seconds"
_GITLEAKS_RULE: Final = re.compile(r"\[GITLEAKS:([^\]]+)\]")
_NO_RULES: Final = (
    "The push sent nothing: the brain gate has no private rules. Write .data/gitleaks/domain.toml "
    "with devops devcontainer post-start, or set roadmap.brain.private_rules_path."
)
_NO_GITLEAKS: Final = "The push sent nothing: gitleaks did not check the notes ({status})."
_NO_HUB: Final = "The push sent nothing: the notes of this checkout cannot be read ({cause})."
_NO_QUARANTINE: Final = (
    "The quarantine {path} cannot be changed, so it does not name the notes that stay here."
)
_TOO_MANY: Final = (
    "The push sent nothing: {gone} of the {held} entries of {harness} for {repo} would end, and one "
    "push ends at most {share:.0%} of them. An entry ends when its note is gone, or when a rule now "
    "holds the note back (a secret, a private name or the type user). Check the folder of the "
    "notes. Push from one checkout of a repository only, because two checkouts end the entries of "
    "each other. When these entries must end, run devops brain feedback <id> --op tombstone for "
    "each one, and add --owner-scope for the scope owner: {ids}."
)


@dataclass(frozen=True)
class NoteToFix:
    """A local note whose entry the brain no longer trusts, with the state or the deny of it."""

    name: str
    reason: str


OUTCOMES: Final = ("created", "updated", "deleted", "known", "quarantined", "waiting")


@dataclass
class PushResult:
    """What one push did. `counts` holds the number of notes by harness and outcome, `held` the
    number of notes that stay here by rule, and `stopped` what ended the push early. `cause` is the
    same for a file, with no words of the server."""

    counts: Counter[tuple[str, str]] = field(default_factory=Counter)
    held: Counter[str] = field(default_factory=Counter)
    to_fix: list[NoteToFix] = field(default_factory=list)
    stopped: str = ""
    cause: str = ""
    is_failure: bool = False

    def stop(self, text: str, cause: str | None = None, *, is_failure: bool = False) -> None:
        """End the push with `text`, and with `cause` in the place of it for a file."""
        self.stopped = f"{self.stopped} {text}".strip()
        self.cause = f"{self.cause} {text if cause is None else cause}".strip()
        self.is_failure = self.is_failure or is_failure

    def of(self, outcome: str) -> int:
        """The number of notes with `outcome`."""
        return sum(number for (_, name), number in self.counts.items() if name == outcome)

    def value(self) -> dict[str, Any]:
        """The result as the JSON of the command holds it."""
        return {
            **{name: self.of(name) for name in OUTCOMES},
            "held": dict(sorted(self.held.items())),
            "to_fix": [{"note": note.name, "reason": note.reason} for note in self.to_fix],
            "stopped": self.stopped,
        }


@dataclass
class _Entry:
    """What the brain holds under one identifier of one scope. `harness` is empty for an entry that
    this command did not write."""

    harness: str = ""
    state: str = ""
    rev: str = ""
    pending: set[str] = field(default_factory=set)
    is_ending: bool = False
    deny: Mapping[str, Any] = field(default_factory=dict)

    @property
    def is_deleted(self) -> bool:
        """Whether a tombstone ended the text, or waits to end it."""
        ended = self.state == _RETIRED and self.deny.get("reason") == TOMBSTONE
        return self.is_ending or ended

    @property
    def is_held(self) -> bool:
        """Whether the brain holds a text that a tombstone would end."""
        live = self.state not in ("", _RETIRED) and not self.is_ending
        return bool(self.pending) or live

    def knows(self, rev: str) -> bool:
        """Whether the brain holds the text of `rev`, in any state that is not a deleted note."""
        return rev in self.pending or (rev == self.rev and not self.is_deleted)

    def denies(self, rev: str) -> bool:
        """Whether the brain refuses the text of `rev`."""
        reason = self.deny.get("reason")
        return reason in ("wrong", "purged") or (
            reason == "capacity" and self.deny.get("rev") == rev
        )


type _Key = tuple[str, str]


# ── the local gate ────────────────────────────────────────────────────────────────────────


def _text(note: MemoryNote) -> str:
    request = note.request
    return "\n".join([note.name, request.title, request.body, *request.sources])


def _gate_rule(note: MemoryNote) -> str | None:
    """The rule of the privacy gate that holds `note` back: a refusal or a private name. The word
    list of the security class marks a note and holds none back. The gate reads the private rules
    for each text, so it says each time if it had any: the file can go away during the push."""
    result = gate_text(_text(note))
    if not result.public_allowed:
        raise BrainMemoryError(_NO_RULES)
    private = (label for label in result.private_rules if label != "security")
    return result.refused or next(private, None)


def _leaks(notes: Sequence[MemoryNote]) -> dict[str, str]:
    """The rule of gitleaks by the identifier of each note that it finds a secret in. The mark that
    turns gitleaks off for a line does not work in a note."""
    if not notes:
        return {}
    with tempfile.TemporaryDirectory(prefix="devops-brain-memory-") as folder:
        root = Path(folder)
        (root / ".gitleaks.toml").write_text(_read_packaged_gitleaks_toml(), encoding="utf-8")
        for note in notes:
            text = _text(note).replace("gitleaks:allow", "gitleaks allow")
            (root / f"{note.identifier}.md").write_text(text, encoding="utf-8")
        outcome = run_gitleaks_scan(root)
    if outcome.status != "ran":
        raise BrainMemoryError(_NO_GITLEAKS.format(status=outcome.status))
    found: dict[str, str] = {}
    for finding in outcome.findings:
        rule = _GITLEAKS_RULE.search(finding.title)
        name = Path(finding.location.partition(":")[0]).stem
        found[name] = f"gitleaks:{rule[1] if rule else 'secret'}"
    if not found.keys() <= {note.identifier for note in notes}:
        raise BrainMemoryError(_NO_GITLEAKS.format(status="a finding names no note"))
    return found


def local_notes(root: Path, repo: str, *, with_gitleaks: bool = True) -> MemoryNotes:
    """The notes of the main checkout `root` after the local gate, with each note that a rule holds
    back in `held`. A gate that cannot run raises `BrainMemoryError`."""
    if not load_private_rules(private_rule_file(load_settings()))[1]:
        raise BrainMemoryError(_NO_RULES)
    try:
        found = read_notes(root, repo)
    except (OSError, ValueError) as exc:
        raise BrainMemoryError(_NO_HUB.format(cause=type(exc).__name__)) from None
    rules = {note.identifier: rule for note in found.notes if (rule := _gate_rule(note))}
    if with_gitleaks:
        rules |= _leaks([note for note in found.notes if note.identifier not in rules])
    for note in found.notes:
        if (rule := rules.get(note.identifier)) is not None:
            found.held.append(HeldNote(note.name, note.harness, note.identifier, rule))
    found.notes = [note for note in found.notes if note.identifier not in rules]
    return found


# ── the quarantine ────────────────────────────────────────────────────────────────────────


def _own_line(line: str, repo: str) -> dict[str, Any] | None:
    """The record of `line` when a push of the notes of `repo` wrote it."""
    try:
        held = json.loads(line)
    except ValueError:
        return None
    if not isinstance(held, dict) or held.get("adapter") != Adapter.MEMORY:
        return None
    return held if held.get("repository") == repo.casefold() else None


def _keep(repo: str, held: Iterable[HeldNote], refused: Mapping[str, Mapping[str, Any]]) -> None:
    """Replace the lines of `repo` by one line for each held note. A note that was held before for
    the same rule keeps the time of its line. `refused` holds what the endpoint said of a note. It
    raises the errors of the file."""
    now = datetime.now(UTC).isoformat(timespec="seconds")

    def change(lines: list[str]) -> list[str]:
        own = [record for line in lines if (record := _own_line(line, repo)) is not None]
        since = {(record.get("identifier"), record.get("rule")): record.get("at") for record in own}
        kept = [line for line in lines if _own_line(line, repo) is None]
        for note in held:
            record = {
                "at": since.get((note.identifier, note.rule)) or now,
                "rule": note.rule,
                "adapter": Adapter.MEMORY,
                "repository": repo.casefold(),
                "harness": note.harness,
                "identifier": note.identifier,
                **refused.get(note.identifier, {}),
            }
            kept.append(json.dumps(record))
        return kept

    _rewrite(change)


def _refused_before(repo: str) -> dict[tuple[str, str], dict[str, Any]]:
    """The lines of `repo` that a refusal of the endpoint left, by the identifier and the rev of the
    text. With no readable file, the push sends such a text one more time."""
    try:
        lines = quarantine_file().read_text(encoding="utf-8").splitlines()
    except OSError, ValueError:
        return {}
    own = (_own_line(line, repo) for line in lines)
    return {
        (str(record.get("identifier")), str(record.get("rev"))): record
        for record in own
        if record is not None and record.get("rule") in _FORM_RULES
    }


# ── the comparison ────────────────────────────────────────────────────────────────────────


def _entries(answer: Mapping[str, Any], repo: str) -> dict[_Key, _Entry]:
    """What the brain holds for this client, by scope and identifier. A pending tombstone comes from
    the feedback command, so its row names no adapter of a note."""
    entries: dict[_Key, _Entry] = {}
    tombstone = rev_of("", TOMBSTONE)
    for row in answer["ids"]:
        entry = entries.setdefault((row["scope"], row["identifier"]), _Entry())
        is_note = row["adapter"] == Adapter.MEMORY
        if is_note and row["repository"].casefold() == repo.casefold():
            entry.harness = row["harness"]
        if row["state"] != _PENDING:
            entry.state, entry.rev = row["state"], row["rev"]
        elif row["rev"] == tombstone:
            entry.is_ending = True
        elif is_note:
            entry.pending.add(row["rev"])
    for denied in answer["deny"]:
        key = (str(denied.get("scope")), str(denied.get("identifier")))
        entries.setdefault(key, _Entry()).deny = denied
    return entries


def _gone(found: MemoryNotes, entries: Mapping[_Key, _Entry]) -> list[tuple[_Key, str]]:
    """The entries of the notes of this checkout that must end, each with its harness. More of them
    than one push ends raise `BrainMemoryError`. The limit is for each harness, and it counts only
    the entries that this push can end. An entry whose note went to another scope ends too, and it
    does not count: the brain keeps the text."""
    here = {(note.scope, note.identifier) for note in found.notes}
    moved = {note.identifier for note in found.notes}
    kept = found.kept | {note.identifier for note in found.held if note.rule in KEPT_RULES}
    gone = [
        (key, entry.harness)
        for key, entry in entries.items()
        if entry.harness in found.whole and entry.is_held and key not in here and key[1] not in kept
    ]
    held = Counter(entry.harness for entry in entries.values() if entry.is_held)
    for harness in sorted(found.whole):
        lost = [
            f"{name} ({scope})" for (scope, name), of in gone if of == harness and name not in moved
        ]
        if len(lost) > max(1, held[harness] * MAX_DELETED_SHARE):
            more = f" and {len(lost) - _SHOWN_IDS} more" if len(lost) > _SHOWN_IDS else ""
            raise BrainMemoryError(
                _TOO_MANY.format(
                    gone=len(lost),
                    held=held[harness],
                    harness=harness,
                    repo=found.repo,
                    share=MAX_DELETED_SHARE,
                    ids=", ".join(lost[:_SHOWN_IDS]) + more,
                )
            )
    return gone


def shown_name(note: MemoryNote | HeldNote) -> str:
    """The name of a note for the output, or its identifier when the gate finds a private word in the
    name or has no private rules."""
    result = gate_text(note.name)
    is_private = result.refused or result.private_rules or not result.public_allowed
    return note.identifier if is_private else note.name


def _to_fix(note: MemoryNote, entry: _Entry) -> NoteToFix | None:
    """The note when the brain holds its text as old, or refuses it."""
    if entry.denies(note.rev):
        return NoteToFix(shown_name(note), str(entry.deny["reason"]))
    if entry.knows(note.rev) and entry.state in ("stale", "superseded"):
        return NoteToFix(shown_name(note), entry.state)
    return None


def notes_to_fix(root: Path, repo: str, answer: Mapping[str, Any]) -> dict[str, list[NoteToFix]]:
    """The notes of the main checkout `root` to fix or delete, by harness. `answer` holds the ids of
    the client. Nothing leaves here, so gitleaks does not run."""
    entries = _entries(answer, repo)
    found: dict[str, list[NoteToFix]] = {}
    for note in read_notes(root, repo).notes:
        entry = entries.get((note.scope, note.identifier), _Entry())
        if (to_fix := _to_fix(note, entry)) is not None:
            found.setdefault(note.harness, []).append(to_fix)
    return found


# ── the push ──────────────────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class _Step:
    """One write: the tombstone of an entry, or a note that the brain lacks."""

    harness: str
    outcome: str
    request: ProposalRequest
    note: MemoryNote | None = None


@dataclass
class _Push:
    """One push: the notes, and what happened to each. `before` holds what the endpoint refused in a
    push before this one. No record starts more than `max_seconds` after `started`, a reading of the
    monotonic clock."""

    found: MemoryNotes
    before: Mapping[tuple[str, str], Mapping[str, Any]]
    started: float
    max_seconds: float
    result: PushResult = field(default_factory=PushResult)
    refused: dict[str, dict[str, Any]] = field(default_factory=dict)

    @property
    def is_over(self) -> bool:
        """Whether the push reached its time limit."""
        return clock.monotonic() - self.started >= self.max_seconds

    def count(self, harness: str, outcome: str) -> None:
        self.result.counts[str(harness), outcome] += 1

    def hold(self, note: MemoryNote, rule: str, max_schema: int | None = None) -> None:
        """Keep `note` here, because the endpoint refused it with `rule`."""
        self.found.held.append(HeldNote(note.name, note.harness, note.identifier, rule))
        self.refused[note.identifier] = {"rev": note.rev, "max_schema": max_schema}

    def hold_again(self, note: MemoryNote, max_schema: int | None) -> bool:
        """Keep `note` here when the endpoint refused the same text before and reads no other schema
        now. `max_schema` is None for an endpoint that did not answer."""
        held = self.before.get((note.identifier, note.rev))
        if held is None:
            return False
        then = held.get("max_schema")
        if None not in (then, max_schema) and then != max_schema:
            return False
        self.hold(note, held["rule"], then)
        return True


def _steps(push: _Push, entries: Mapping[_Key, _Entry], max_schema: int | None) -> list[_Step]:
    """The writes of the push: the tombstones first, because such a text must leave the brain, and
    then each note that the brain lacks."""
    steps = [
        _Step(
            harness,
            "deleted",
            ProposalRequest(TOMBSTONE, "", scope, identifier=identifier, private_source=True),
        )
        for (scope, identifier), harness in _gone(push.found, entries)
    ]
    for note in push.found.notes:
        entry = entries.get((note.scope, note.identifier), _Entry())
        if (to_fix := _to_fix(note, entry)) is not None:
            push.result.to_fix.append(to_fix)
        if entry.denies(note.rev) or entry.knows(note.rev):
            push.count(note.harness, "known")
        elif not push.hold_again(note, max_schema):
            is_new = not (entry.state or entry.pending)
            outcome = "created" if is_new else "updated"
            steps.append(_Step(note.harness, outcome, note.request, note))
    return steps


def _answer(request: ProposalRequest, repo: str) -> str:
    """What the brain answers to one record: `pending`, `known`, or its refusal. Any other failure
    raises the error of the call."""
    try:
        sent = send_proposal(request, repository=repo, keep=False)
    except BrainEndpointRecordError:
        raise
    except BrainEndpointError as exc:
        if (answer := refused_answer(str(exc))) is None:
            raise
        return answer
    return sent.status if sent.ok else sent.answer


def _record_answer(push: _Push, step: _Step, answer: str) -> None:
    """Count the step, or hold the note back that the brain refused. A tombstone that the brain
    refuses finds no entry of this client, so nothing is left to end."""
    if step.note is None:
        push.count(step.harness, step.outcome)
    elif answer == "known":
        push.count(step.harness, "known")
    elif answer == _PENDING:
        push.count(step.harness, step.outcome)
    else:
        push.hold(step.note, answer)


def _run(push: _Push, steps: Sequence[_Step]) -> None:
    """Send each step, one record in each call. The first failure of the endpoint, a store that takes
    no more and the time limit end the run, and the rest waits for the next push. The limit is read
    between two records, so a call that started comes to its end."""
    for place, step in enumerate(steps):
        answer = ""
        try:
            if push.is_over:
                push.result.stop(_LIMIT.format(seconds=push.max_seconds))
            else:
                answer = _answer(step.request, push.found.repo)
        except BrainEndpointError as exc:
            if isinstance(exc, BrainEndpointRecordError) and step.note is not None:
                push.hold(step.note, exc.rule, exc.max_schema)
                continue
            push.result.stop(str(exc), exc.cause, is_failure=True)
        if answer.startswith(_FULL):
            push.result.stop(answer, next(full for full in _FULL if answer.startswith(full)))
        if push.result.stopped:
            for waiting in steps[place:]:
                push.count(waiting.harness, "waiting")
            return
        _record_answer(push, step, answer)


def push_memory(root: Path, repo: str, *, max_seconds: float = math.inf) -> PushResult:
    """Send the notes of the main checkout `root` of `repo` that the brain lacks, and end the entry
    of each note that is gone. A push that cannot check the notes raises `BrainMemoryError`. Each
    later failure ends the push, and the result names its cause. After `max_seconds`, no more
    records go out."""
    started = clock.monotonic()
    push = _Push(local_notes(root, repo), _refused_before(repo), started, max_seconds)
    result = push.result
    try:
        answer, max_schema = own_ids_and_schema(repo)
        steps = _steps(push, _entries(answer, repo), max_schema)
    except (BrainEndpointError, BrainMemoryError) as exc:
        cause = exc.cause if isinstance(exc, BrainEndpointError) else str(exc)
        result.stop(str(exc), cause, is_failure=True)
        for note in push.found.notes:
            if not push.hold_again(note, None):
                push.count(note.harness, "waiting")
    else:
        _run(push, steps)
    try:
        _keep(repo, push.found.held, push.refused)
    except OSError, ValueError:
        result.stop(_NO_QUARANTINE.format(path=quarantine_file()), is_failure=True)
    for held in push.found.held:
        result.held[held.rule] += 1
        push.count(held.harness, "quarantined")
    for (harness, outcome), number in result.counts.items():
        emit(BRAIN_MEMORY_PUSH_TOTAL, number, {"harness": harness, "outcome": outcome})
    return result


__all__ = [
    "MAX_DELETED_SHARE",
    "OUTCOMES",
    "NoteToFix",
    "PushResult",
    "local_notes",
    "notes_to_fix",
    "push_memory",
    "shown_name",
]
