"""What a direct write into a pending hash cannot do (#11930).

The store user of the endpoint can write the pending hashes of the workstations, so the rev of a
waiting record can name another text than the one that it holds. A verdict of the curator names the
rev that it judged. Each test writes a record itself, runs the accept step and reads the entry.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from fakeredis import FakeServer, FakeValkey

from devops_cli.exceptions.roadmap import BrainStoreError
from devops_cli.roadmap import brain_store
from devops_cli.roadmap.brain_gate import GateOrigin
from devops_cli.roadmap.brain_proposals import accept_proposals, plan_proposals
from devops_cli.roadmap.brain_store import (
    CURATOR_CALLER,
    WORKSTATION_CALLER,
    Adapter,
    Harness,
    Note,
    ProposalRequest,
    ProposeResult,
    propose,
    rev_of,
)
from devops_cli.roadmap.stores.visibility import visibility_of
from tests.support.brain_pending import pending_record

pytestmark = pytest.mark.usefixtures("keyring_store", "roadmap_state_valkey")

REPO = "acme/widgets"
OTHER = "acme/gadgets"
NOW = datetime(2026, 12, 27, 6, 0, tzinfo=UTC)
PRIVATE_RULES = Path(__file__).parent / "fixtures" / "private-rules.toml"
NAME = "a" * 16
TITLE = "Token budget of the stage plan"
BODY = "The stage plan of item 7 keeps its token budget below 40k."
JUDGED = rev_of(BODY)
UNREAD = "A text that nobody judged"
SOURCED = "the proposal names a source"
HELD = "the entry holds this text"
FITS = "the verdict fits its entry"
MISFIT = "the verdict does not fit its entry"

# The fields of the record of a client that deleted its note.
TOMBSTONE: dict[str, Any] = {"op": "tombstone", "kind": "", "title": "", "body": "", "sources": []}


@pytest.fixture(autouse=True)
def _settings(monkeypatch: pytest.MonkeyPatch) -> None:
    """The store serves two public repositories, and the private rule file is there."""
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_REPOS", json.dumps([REPO, OTHER]))
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_BRAIN_PRIVATE_RULES_PATH", str(PRIVATE_RULES))
    for repo in (REPO, OTHER):
        visibility_of(repo, lambda: False)


@pytest.fixture
def reader(valkey_server: FakeServer) -> FakeValkey:
    """A second client of the store that decodes each reply to text."""
    return FakeValkey(server=valkey_server, decode_responses=True)


def _pending(scope: str) -> str:
    return f"roadmap:v1:brain-pending-ws:{scope}"


def _entry(reader: FakeValkey, scope: str = REPO, name: str = NAME) -> dict[str, Any]:
    raw = reader.hget(f"roadmap:v1:brain-entries:{scope}", name)
    entry: dict[str, Any] = json.loads(raw or "{}")
    return entry


def _write(reader: FakeValkey, number: int, scope: str = REPO, **changes: Any) -> None:
    """Write a waiting record with no use of `propose`. Its rev is the judged one, also with another
    body. A record with a larger `number` is a newer one."""
    fields = {
        "identifier": NAME,
        "title": TITLE,
        "body": BODY,
        "rev": JUDGED,
        "created_at": f"2026-12-26T0{number}:00:00+00:00",
    }
    pid = f"{number}" * 16
    record = pending_record(pid, scope, **(fields | changes))
    reader.hset(_pending(scope), pid, json.dumps(record))


def _verdict(op: str, name: str = NAME, **changes: Any) -> None:
    """Send a verdict of the curator on the judged text."""
    request = ProposalRequest(op, "", REPO, identifier=name, target_rev=JUDGED, **changes)
    assert propose(CURATOR_CALLER, request, now=NOW).status == "pending"


def _accept(scope: str = REPO) -> list[tuple[str, str]]:
    return [(item.proposal.op, item.reason) for item in accept_proposals(scope, NOW)]


def _assert_unread_and_private(reader: FakeValkey) -> None:
    """The entry has the judged rev and a title that the curator did not read, and waits."""
    entry = _entry(reader)
    assert (entry["title"], entry["rev"]) == (UNREAD, JUDGED)
    assert (entry["visibility"], entry["review_state"]) == ("private", "pending_review")


@pytest.fixture
def judged(roadmap_state_valkey: Any, reader: FakeValkey) -> dict[str, Any]:
    """An entry whose text the curator judged. Its `publish` waits."""
    _write(reader, 1)
    assert _accept() == [("add", SOURCED)]
    _verdict("publish")
    return _entry(reader)


# ── a verdict and the text that it judged ─────────────────────────────────────────────────


@pytest.mark.usefixtures("judged")
def test_a_new_text_under_the_judged_rev_stays_private(reader: FakeValkey) -> None:
    """The verdict applies to the text from before the run, and the entry then gets the new text
    with the rev of this text."""
    _write(reader, 2, op="update", body=UNREAD)

    assert _accept() == [("publish", FITS), ("update", SOURCED)]

    entry = _entry(reader)
    assert (entry["body"], entry["rev"]) == (UNREAD, rev_of(UNREAD))
    assert (entry["visibility"], entry["review_state"]) == ("private", "pending_review")


@pytest.mark.parametrize("op", ["add", "update"])
def test_the_judged_body_with_a_new_title_changes_no_entry(
    reader: FakeValkey, judged: dict[str, Any], op: str
) -> None:
    """The rev of a text with no note covers its body only, and `propose` answers `known` for the
    same request. So the entry keeps its title and its links, and the verdict fits it."""
    _write(reader, 2, op=op, title=UNREAD, sources=["gh:acme/widgets#8"])

    planned = [(item.verdict, item.reason) for item in plan_proposals(REPO, NOW)]

    assert planned == [("refuse", HELD)]
    assert _accept() == [("publish", FITS), (op, HELD)]
    assert _entry(reader) == judged | {"visibility": "public", "review_state": "approved"}
    assert reader.exists(_pending(REPO)) == 0


# The records that take the judged text out of its entry, before another one brings its body back.
AWAY: list[Any] = [
    pytest.param(REPO, {"body": "Another text."}, id="text"),
    pytest.param(REPO, TOMBSTONE, id="tombstone"),
    pytest.param(OTHER, {}, id="other-scope"),
]


@pytest.mark.usefixtures("judged")
@pytest.mark.parametrize(("scope", "away"), AWAY)
def test_the_judged_body_under_a_new_title_stays_private(
    reader: FakeValkey, scope: str, away: dict[str, Any]
) -> None:
    """The entry then has the judged rev and a title that the curator did not read."""
    _write(reader, 2, scope, **away)
    if scope == OTHER:
        _accept(OTHER)
    _write(reader, 3, title=UNREAD)

    _accept()

    _assert_unread_and_private(reader)
    assert reader.exists("roadmap:v1:brain-pending-curator:acme/widgets") == 0


@pytest.mark.usefixtures("judged")
@pytest.mark.parametrize(("scope", "away"), AWAY)
def test_a_run_that_ends_early_leaves_no_verdict_for_the_texts_that_it_wrote(
    reader: FakeValkey, monkeypatch: pytest.MonkeyPatch, scope: str, away: dict[str, Any]
) -> None:
    """A client can end a run: it changes the type of its pending key while the run reads a link.
    The next run finds the judged rev and another title."""
    slow, real = "gh:acme/widgets#99", brain_store.check_links

    def check_links(refs: Sequence[str], origin: GateOrigin, hosts: Sequence[str]) -> Any:
        if slow in refs:
            reader.delete(_pending(REPO))
            reader.set(_pending(REPO), "x")
        return real(refs, origin, hosts)

    monkeypatch.setattr(brain_store, "check_links", check_links)
    _write(reader, 2, scope, **away)
    if scope == OTHER:
        _accept(OTHER)
    _write(reader, 3, title=UNREAD)
    _write(reader, 4, identifier="b" * 16, sources=[slow])
    with pytest.raises(BrainStoreError, match="failed MULTI"):
        _accept()
    _assert_unread_and_private(reader)
    reader.delete(_pending(REPO))

    assert _accept() == []

    _assert_unread_and_private(reader)


def test_a_pair_verdict_applies_to_the_texts_from_before_the_run(reader: FakeValkey) -> None:
    """A `supersede` ends an entry because of the text of the other one. The other one gets its new
    texts after that."""
    second = "b" * 16
    _write(reader, 1)
    _write(reader, 2, identifier=second)
    assert _accept() == [("add", SOURCED)] * 2
    _verdict("supersede", other=second, other_rev=JUDGED)
    _write(reader, 3, identifier=second, body="Another text.")

    assert _accept() == [("supersede", FITS), ("add", SOURCED)]

    assert (_entry(reader)["state"], _entry(reader)["superseded_by"]) == ("superseded", second)
    assert _entry(reader, name=second)["body"] == "Another text."


def test_a_note_that_comes_back_lets_no_proposal_from_before_its_end_through(
    reader: FakeValkey,
) -> None:
    """The curator made its `update` before the client deleted the note and sent it again."""
    _write(reader, 1)
    _accept()
    text, sources = "A new text.", ("gh:acme/widgets#7",)
    update = ProposalRequest("update", "insight", REPO, TITLE, text, NAME, sources=sources)
    assert propose(CURATOR_CALLER, update, now=NOW).status == "pending"
    _write(reader, 2, **TOMBSTONE)
    _write(reader, 3)

    planned = [(item.proposal.op, item.reason) for item in plan_proposals(REPO, NOW)]
    decided = _accept()

    assert planned == decided
    assert decided == [
        ("tombstone", "the client deleted its note"),
        ("add", SOURCED),
        ("update", f"{MISFIT}: deleted"),
    ]
    assert _entry(reader)["body"] == BODY


def _curator_update(body: str) -> None:
    """Send an `update` of the curator, which is newer than each record of `_write`."""
    request = ProposalRequest(
        "update", "insight", REPO, TITLE, body, NAME, sources=("gh:acme/widgets#7",)
    )
    assert propose(CURATOR_CALLER, request, now=NOW).status == "pending"


def test_a_refused_tombstone_stops_no_proposal_of_the_curator(reader: FakeValkey) -> None:
    """Another client cannot end the entry, so the verdict and the text of the curator still fit."""
    _write(reader, 1)
    _accept()
    _verdict("publish")
    _curator_update("A text of the curator.")
    _write(reader, 2, author="ws-2", **TOMBSTONE)

    planned = [(item.proposal.op, item.reason) for item in plan_proposals(REPO, NOW)]
    decided = _accept()

    no_note = "the client has no such entry"
    assert planned == [("tombstone", no_note), ("update", SOURCED)]
    refused = ("tombstone", f"{no_note}: rights")
    assert decided == [refused, ("publish", FITS), ("update", SOURCED)]
    assert _entry(reader)["body"] == "A text of the curator."


def test_an_accepted_text_stops_no_update_of_the_curator(reader: FakeValkey) -> None:
    """Only the end of a note stops the proposals of the curator from before it."""
    _write(reader, 1)
    _accept()
    _write(reader, 2, body="A text of the client.")
    _curator_update("A text of the curator.")

    planned = [(item.proposal.op, item.reason) for item in plan_proposals(REPO, NOW)]
    decided = _accept()

    assert planned == decided == [("add", SOURCED), ("update", SOURCED)]
    assert _entry(reader)["body"] == "A text of the curator."


def test_the_plan_decides_in_the_order_of_the_run(reader: FakeValkey) -> None:
    """The tombstone is newer than the text of the same note, and the verdict is the newest one. The
    held text is a new one after the end of the note, so the order gives each decision."""
    _write(reader, 1)
    _accept()
    _write(reader, 2)
    _write(reader, 3, **TOMBSTONE)
    _verdict("restore")

    planned = [(item.proposal.op, item.reason) for item in plan_proposals(REPO, NOW)]
    decided = _accept()

    deleted = ("tombstone", "the client deleted its note")
    assert planned == decided == [deleted, ("restore", f"{MISFIT}: deleted"), ("add", SOURCED)]


@pytest.mark.parametrize("op", ["distinct", "conflict"])
@pytest.mark.parametrize(
    ("gone", "runs", "rule"),
    [
        pytest.param(NAME, 1, "deleted", id="first-in-the-same-run"),
        pytest.param(NAME, 2, "state", id="first-in-an-earlier-run"),
        pytest.param("b" * 16, 1, "other", id="second-in-the-same-run"),
        pytest.param("b" * 16, 2, "other", id="second-in-an-earlier-run"),
    ],
)
def test_a_label_names_no_entry_that_ended(
    reader: FakeValkey, op: str, gone: str, runs: int, rule: str
) -> None:
    """The client deletes the note of one entry after the curator judged the pair."""
    second = "b" * 16
    _write(reader, 1)
    _write(reader, 2, identifier=second)
    _accept()
    kept = NAME if gone == second else second
    before = _entry(reader, name=kept)
    _write(reader, 3, identifier=gone, **TOMBSTONE)
    if runs == 2:
        _accept()
    _verdict(op, other=second, other_rev=JUDGED)

    decided = _accept()

    assert decided[-1] == (op, f"{MISFIT}: {rule}")
    assert _entry(reader, name=kept) == before


# ── the rev that the entry gets ───────────────────────────────────────────────────────────

NOTE = Note(REPO, Harness.CLAUDE_CODE, Adapter.MEMORY)


def _propose(**changes: Any) -> ProposeResult:
    fields: dict[str, Any] = {
        "op": "add",
        "kind": "insight",
        "scope": REPO,
        "title": TITLE,
        "body": BODY,
        "origin_key": "note-1",
        "sources": ("gh:acme/widgets#7",),
    }
    return propose(WORKSTATION_CALLER, ProposalRequest(**(fields | changes)), now=NOW)


@pytest.mark.parametrize("note", [None, NOTE], ids=["plain", "note"])
@pytest.mark.parametrize(
    "change",
    [
        {"title": "A new title"},
        {"kind": "lesson"},
        {"sources": ("gh:acme/widgets#8",)},
        {"body": f"  {BODY}\r\n"},
        {"body": "A new text."},
    ],
    ids=["title", "kind", "sources", "spaces", "body"],
)
def test_the_accept_step_knows_the_texts_that_propose_knows(
    reader: FakeValkey, note: Note | None, change: dict[str, Any]
) -> None:
    """The rev of a note also covers its title and its kind. A text that `propose` knows changes no
    entry when a direct write sends it, and another one is written."""
    sent = _propose(note=note, **change)
    changed = json.loads(reader.hget(_pending(REPO), sent.id) or "{}")
    reader.delete(_pending(REPO))
    _propose(note=note)
    ((op, reason),) = _accept()
    before = _entry(reader, name=changed["identifier"])

    answer = _propose(note=note, **change).status
    reader.hset(_pending(REPO), changed["id"], json.dumps(changed))
    decided = _accept()

    assert (op, reason, answer in {"known", "pending"}) == ("add", SOURCED, True)
    assert decided == [("add", HELD if answer == "known" else SOURCED)]
    entry = _entry(reader, name=changed["identifier"])
    assert (entry == before) == (answer == "known")
    assert _propose(note=note, **change).status == "known"


OLD: dict[str, Any] = {
    "author": "ws-1",
    "body": "The body.",
    "created_at": "2026-12-16T06:00:00+00:00",
    "kind": "insight",
    "marks": [],
    "origin_class": "workstation",
    "scope": REPO,
    "sources": ["gh:acme/widgets#7"],
    "title": "The title",
}
SENT_BY = {"adapter": "devops-cli", "client": "ws-1", "harness": "devops-cli", "session": ""}
OLD_NOTE = OLD | {
    "gate_private": True,
    "id": "3a0dd093571073aa",
    "identifier": "53235463d2a0b51d",
    "op": "add",
    "provenance": SENT_BY
    | {"adapter": "memory", "harness": "claude-code", "repository": "acme/widgets"},
    "rev": "6abd570654111c889a42f15a1db6bf3ae7a29642856a773a627b283f48641232",
    "schema": 2,
    "valid_from": "2026-12-01T00:00:00+00:00",
}
OLD_ADD = OLD | {
    "gate_private": False,
    "id": "12615214b23494e1",
    "identifier": "1a2da7ad2840e127",
    "op": "add",
    "provenance": SENT_BY,
    "rev": "bf47b974ad596371180dd5dd35666cf9d54452be0f8826dc0ecde2a11b7fd209",
    "schema": 1,
}
OLD_UPDATE = OLD_ADD | {"id": "d8fffc047d8d2bcc", "identifier": NAME, "op": "update"}


@pytest.mark.parametrize(
    ("old", "again"),
    [
        pytest.param(OLD_NOTE, {"note": NOTE}, id="note"),
        pytest.param(OLD_ADD, {}, id="add"),
        pytest.param(OLD_UPDATE, {"op": "update", "identifier": NAME}, id="update"),
    ],
)
def test_a_waiting_record_of_release_0_444_0_gets_its_entry(
    reader: FakeValkey, old: dict[str, Any], again: dict[str, Any]
) -> None:
    """The records are the ones that this release wrote. The next push of the same text is known."""
    if old["op"] == "update":
        _write(reader, 1)
        _accept()
    reader.hset(_pending(REPO), old["id"], json.dumps(old))

    assert _accept() == [(old["op"], SOURCED)]

    entry = _entry(reader, name=old["identifier"])
    assert (entry["title"], entry["rev"]) == ("The title", old["rev"])
    answer = _propose(title="The title", body="The body.", **again)
    assert (answer.status, reader.exists(_pending(REPO))) == ("known", 0)


def test_a_held_text_still_moves_to_another_scope(reader: FakeValkey) -> None:
    """`propose` compares a text with the entry of the requested scope only, so the same text is new
    in another scope."""
    _write(reader, 1)
    _accept()
    _write(reader, 2, OTHER)

    assert _accept(OTHER) == [("add", SOURCED)]

    assert (_entry(reader), _entry(reader, OTHER)["rev"]) == ({}, JUDGED)


def test_a_scope_with_no_room_denies_the_text_and_not_the_rev_of_the_record(
    reader: FakeValkey, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A deny of the rev that the record claims would refuse the text of another proposal."""
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_BRAIN_ENTRIES_REPO_MAX", "1")
    _write(reader, 1)
    _accept()
    _write(reader, 2, identifier="b" * 16, body=UNREAD)

    ((_, reason),) = _accept()

    deny = json.loads(reader.hget(brain_store.deny_key(REPO), "b" * 16) or "{}")
    assert reason == "the scope holds no room for the entry"
    assert (deny["reason"], deny["rev"]) == ("capacity", rev_of(UNREAD))


def test_the_plan_gives_the_decisions_of_the_run_on_each_text(reader: FakeValkey) -> None:
    """The plan writes nothing, so it keeps in mind which entry the run would end or write before
    the next proposal."""
    kept, gone = "b" * 16, "c" * 16
    for number, name in ((1, kept), (2, gone)):
        _write(reader, number, identifier=name)
    _accept()
    _write(reader, 3, identifier=gone, **TOMBSTONE)
    _write(reader, 4, identifier=gone)
    _write(reader, 5, identifier=kept, title=UNREAD)
    _write(reader, 6, identifier=kept, body="Another text.")
    _write(reader, 7, identifier=kept, title=UNREAD)

    planned = [(item.proposal.id, item.reason) for item in plan_proposals(REPO, NOW)]
    decided = [(item.proposal.id, item.reason) for item in accept_proposals(REPO, NOW)]

    assert planned == decided
    reasons = ["the client deleted its note", SOURCED, HELD, SOURCED, SOURCED]
    assert [reason for _, reason in decided] == reasons
