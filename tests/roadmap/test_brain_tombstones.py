"""The tombstone of a workstation: a deleted note leaves the project brain (#11736).

A client that deleted a note sends the op `tombstone` for its entry. `propose` takes back the
pending proposals of the note at once, and the accept step retires the entry through the one writer
function. Each test seeds the in-memory Valkey, sends proposals through `propose`, runs the accept
step and reads the store with a second client.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fakeredis import FakeServer, FakeValkey

from devops_cli.exceptions.roadmap import BrainStoreError
from devops_cli.roadmap import brain_store, brain_upkeep
from devops_cli.roadmap.brain_durable import (
    EntriesCache,
    digest_lines,
    list_entries,
    read_entry,
    search_entries,
)
from devops_cli.roadmap.brain_gate import GateOrigin
from devops_cli.roadmap.brain_proposals import accept_proposals, plan_proposals
from devops_cli.roadmap.brain_store import (
    CURATOR_CALLER,
    WORKSTATION_CALLER,
    Caller,
    Note,
    ProposalRequest,
    ProposeResult,
    propose,
    rev_of,
    write_entries,
)
from devops_cli.roadmap.brain_visibility import Purpose, Reader, allowed_visibility
from devops_cli.roadmap.stores.visibility import visibility_of
from devops_cli.telemetry.instruments import BRAIN_PROPOSALS_TOTAL
from tests.support.fakes.otlp import FakeCollector

pytestmark = pytest.mark.usefixtures("keyring_store", "roadmap_state_valkey")

REPO = "acme/widgets"
NOW = datetime(2026, 12, 26, 21, 0, tzinfo=UTC)
NOW_TEXT = "2026-12-26T21:00:00+00:00"
BEFORE = "2026-12-01T06:00:00+00:00"
ENTRIES = f"roadmap:v1:brain-entries:{REPO}"
PENDING = f"roadmap:v1:brain-pending-ws:{REPO}"
CURATOR_PENDING = f"roadmap:v1:brain-pending-curator:{REPO}"
DENY = f"roadmap:v1:brain-deny:{REPO}"
REVS = "roadmap:v1:brain-rev"
BODY = "The stage plan keeps its token budget below 40k."
PRIVATE_RULES = Path(__file__).parent / "fixtures" / "private-rules.toml"
OTHER_CLIENT = Caller(GateOrigin.WORKSTATION, "ws-2")
DELETED = {
    "state": "retired",
    "visibility": "private",
    "ended_by": "tombstone",
    "invalid_at": NOW_TEXT,
    "updated_at": NOW_TEXT,
}


@pytest.fixture(autouse=True)
def _settings(monkeypatch: pytest.MonkeyPatch) -> None:
    """The store serves one public repository, the private rule file is there, so an entry can
    become public, and no link check sends a request."""
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_REPOS", json.dumps([REPO]))
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_BRAIN_PRIVATE_RULES_PATH", str(PRIVATE_RULES))
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_BRAIN_URL_HOSTS", json.dumps([]))
    visibility_of(REPO, lambda: False)


@pytest.fixture
def reader(valkey_server: FakeServer) -> FakeValkey:
    """A second client of the store that decodes each reply to text."""
    return FakeValkey(server=valkey_server, decode_responses=True)


def _add(body: str = BODY, *, note: str = "note-1", caller: Caller = WORKSTATION_CALLER) -> Any:
    """Send the note `note` of a client as a proposal."""
    request = ProposalRequest(
        op="add",
        kind="insight",
        scope=REPO,
        title="Token budget",
        body=body,
        origin_key=note,
        sources=(f"gh:{REPO}#7",),
    )
    return propose(caller, request, now=NOW)


def _note_id(note: str = "note-1", client: str = "ws-1") -> str:
    """The identifier that the store gives the note `note` of a client."""
    return brain_store.h16(client, WORKSTATION_CALLER.harness if client == "ws-1" else "", note)


NOTE = _note_id()


def _seed(reader: FakeValkey, name: str = NOTE, **changes: Any) -> dict[str, Any]:
    """Write a public, approved entry of the client `ws-1`, with `changes` set."""
    record = {
        "schema": 1,
        "identifier": name,
        "rev": rev_of(BODY),
        "kind": "insight",
        "title": "Token budget",
        "body": BODY,
        "scope": REPO,
        "visibility": "public",
        "gate_private": False,
        "review_state": "approved",
        "links": [{"ref": f"gh:{REPO}#7", "checked": False}],
        "origin_class": "workstation",
        "provenance": {"client": "ws-1", "harness": "devops-cli"},
        "marks": [],
        "state": "active",
        "created_at": BEFORE,
        "updated_at": BEFORE,
        "valid_from": BEFORE,
    } | changes
    reader.hset(ENTRIES, name, json.dumps(record, sort_keys=True))
    return record


def _entry(reader: FakeValkey, name: str = NOTE) -> dict[str, Any]:
    record: dict[str, Any] = json.loads(reader.hget(ENTRIES, name) or "{}")
    return record


def _delete(
    name: str = NOTE, *, caller: Caller = WORKSTATION_CALLER, now: datetime = NOW
) -> ProposeResult:
    """Send the tombstone of the note `name`."""
    request = ProposalRequest(op="tombstone", kind="", scope=REPO, identifier=name)
    return propose(caller, request, now=now)


def _accept(now: datetime = NOW) -> list[tuple[str, str]]:
    """Run the accept step, and give the op and the state of each decision in order."""
    return [(d.proposal.op, d.state.value) for d in accept_proposals(REPO, now)]


# ── the entry of a deleted note ───────────────────────────────────────────────────────────


@pytest.mark.parametrize("kind", ["insight", "decision"])
@pytest.mark.parametrize("state", ["active", "stale", "superseded", "retired"])
def test_a_tombstone_retires_the_entry_and_makes_it_private(
    reader: FakeValkey, state: str, kind: str
) -> None:
    before = _seed(reader, state=state, kind=kind)

    assert _delete().status == "pending"
    assert _accept() == [("tombstone", "accepted")]

    assert _entry(reader) == before | DELETED
    assert json.loads(reader.hget(DENY, NOTE) or "{}")["reason"] == "tombstone"
    (seconds,) = reader.execute_command("HTTL", DENY, "FIELDS", 1, NOTE)
    assert 0 < seconds <= 30 * 86_400
    assert (reader.hgetall(PENDING), reader.hgetall(REVS)) == ({}, {REPO: "1"})


def _public_session() -> Reader:
    return Reader(GateOrigin.WORKSTATION, "ws-3", REPO, repo_public=True)


@pytest.mark.parametrize(
    "read",
    [
        pytest.param(
            lambda: search_entries("token budget", _public_session(), cache=EntriesCache()),
            id="search",
        ),
        pytest.param(
            lambda: read_entry(f"entry:{NOTE}", _public_session(), cache=EntriesCache()),
            id="show",
        ),
        pytest.param(
            lambda: list_entries(_public_session(), cache=EntriesCache())["entries"], id="list"
        ),
        pytest.param(
            lambda: digest_lines(
                replace(_public_session(), client="ws-1", harness="kilo"),
                8_000,
                cache=EntriesCache(),
            ),
            id="digest",
        ),
    ],
)
def test_a_public_session_reads_no_deleted_note(
    reader: FakeValkey, read: Callable[[], Any]
) -> None:
    """A public entry is there before the accept step and is gone after it."""
    _seed(reader)
    assert read()

    _delete()
    _accept()

    assert not read()


@pytest.mark.parametrize("purpose", [Purpose.SEARCH, Purpose.JOB_DIGEST, Purpose.PUBLIC])
def test_no_purpose_of_a_public_session_admits_a_deleted_note(
    reader: FakeValkey, purpose: Purpose
) -> None:
    """The rule itself refuses the entry, so a reader that forgets the state gives no text. The
    start digest is for the client of the note, and its reader checks the state."""
    _seed(reader)
    session = Reader(
        GateOrigin.WORKSTATION, "ws-1", REPO, repo_public=True, purpose=purpose, harness="kilo"
    )
    rule = allowed_visibility(session, REPO)
    assert rule is not None
    assert rule.admits(_entry(reader))

    _delete()
    _accept()

    assert not rule.admits(_entry(reader))


def test_a_second_tombstone_changes_no_date(reader: FakeValkey) -> None:
    """The entry leaves the store 30 days after the first tombstone, so a second one must not
    start that time again."""
    _seed(reader)
    _delete()
    _accept()
    later = NOW + timedelta(days=5)

    result = _delete(now=later)

    assert (result.status, result.state) == ("known", "retired")
    assert _accept(later) == []
    assert _entry(reader)["updated_at"] == NOW_TEXT


def test_the_id_that_a_search_prints_names_the_entry(reader: FakeValkey) -> None:
    """A search prints `entry:<id>`, and a feedback op takes that form too."""
    _seed(reader)

    assert _delete(f"entry:{NOTE}").status == "pending"
    _accept()

    assert _entry(reader)["state"] == "retired"


def test_a_tombstone_takes_back_a_pending_note_with_a_class(reader: FakeValkey) -> None:
    """A tombstone names a note by its identifier only, so it also takes back a pending note that has
    a class (#11734)."""
    sent = ProposalRequest(
        op="add",
        kind="insight",
        scope=REPO,
        title="Token budget",
        body=BODY,
        origin_key="n",
        note=Note(repository=REPO, security=True),
    )
    assert propose(WORKSTATION_CALLER, sent, now=NOW).status == "pending"
    (pending,) = map(json.loads, reader.hvals(PENDING))

    result = _delete(pending["identifier"], caller=WORKSTATION_CALLER)

    assert (result.status, result.state) == ("known", "withdrawn")
    assert reader.hgetall(PENDING) == {}


def test_a_note_can_return_after_a_tombstone_that_holds_a_text(reader: FakeValkey) -> None:
    """The rev of a tombstone covers no text, also when its request holds one. So the store finds the
    tombstone that waits, and takes the same note again before the accept step (#11734)."""
    _add()
    assert _accept() == [("add", "accepted")]
    ended = ProposalRequest(
        op="tombstone", kind="", scope=REPO, title="Token budget", body=BODY, identifier=NOTE
    )
    assert propose(WORKSTATION_CALLER, ended, now=NOW).status == "pending"

    assert _add().status == "pending"


# ── a note that still waits ───────────────────────────────────────────────────────────────


def test_a_tombstone_takes_back_a_pending_note(reader: FakeValkey) -> None:
    """The proposal goes at once, in mode `plan` too, so no later run writes an entry."""
    assert _add().status == "pending"

    result = _delete()

    assert (result.status, result.state, result.ok) == ("known", "withdrawn", True)
    assert reader.hgetall(PENDING) == {}
    assert _accept() == []
    assert reader.hgetall(ENTRIES) == {}


@pytest.mark.parametrize(
    "damaged",
    [
        pytest.param(json.dumps({"identifier": NOTE, "op": ["add"]}), id="op-is-a-list"),
        pytest.param("[" * 200_000, id="too-deep"),
        pytest.param("7", id="number"),
    ],
)
def test_a_damaged_record_stops_no_tombstone(reader: FakeValkey, damaged: str) -> None:
    """The tombstone reads each pending record of the scope. One that is damaged stays, and the note
    of the client goes (#11904)."""
    _add()
    reader.hset(PENDING, "damaged", damaged)

    deleted = _delete()

    assert deleted.answer == "known:withdrawn"
    assert reader.hkeys(PENDING) == ["damaged"]


def test_a_tombstone_takes_back_a_pending_update_and_ends_the_old_text(
    reader: FakeValkey,
) -> None:
    before = _seed(reader)
    assert _add("A new text of the note.").status == "pending"

    assert _delete().status == "pending"

    assert _accept() == [("tombstone", "accepted")]
    assert _entry(reader) == before | DELETED


# ── another client ────────────────────────────────────────────────────────────────────────


def test_a_client_cannot_delete_the_entry_of_another_client(reader: FakeValkey) -> None:
    """The feedback that the client sent for that entry stays too: it is no text of a note."""
    before = _seed(reader)
    flag = ProposalRequest(op="wrong", kind="", scope=REPO, identifier=NOTE)
    assert propose(OTHER_CLIENT, flag, now=NOW).status == "pending"
    held = reader.hgetall(PENDING)

    result = _delete(caller=OTHER_CLIENT)

    assert (result.status, result.rule) == ("refused", "rights")
    assert (_entry(reader), reader.hgetall(PENDING)) == (before, held)


def test_a_client_cannot_take_back_the_proposal_of_another_client(reader: FakeValkey) -> None:
    _add()
    held = reader.hgetall(PENDING)

    result = _delete(caller=OTHER_CLIENT)

    assert (result.status, result.rule) == ("refused", "rights")
    assert reader.hgetall(PENDING) == held


def test_a_tombstone_of_an_unknown_note_is_refused(reader: FakeValkey) -> None:
    result = _delete("9" * 16)

    assert (result.status, result.rule) == ("refused", "rights")
    assert reader.hgetall(PENDING) == {}


def test_the_writer_checks_the_client_again(reader: FakeValkey) -> None:
    """The entry can get the text of another client while the tombstone waits."""
    _seed(reader)
    _delete()
    taken = _seed(reader, provenance={"client": "ws-2"})

    assert _accept() == [("tombstone", "refused")]
    assert (_entry(reader), reader.hgetall(PENDING), reader.hgetall(DENY)) == (taken, {}, {})


@pytest.mark.parametrize("origin", ["job", "curator"])
def test_the_writer_takes_a_tombstone_of_a_workstation_only(origin: str) -> None:
    pending = {"op": "tombstone", "origin_class": origin, "scope": REPO, "identifier": NOTE}

    with pytest.raises(BrainStoreError, match="does not apply the op tombstone"):
        write_entries([pending], now=NOW)


# ── the same note again ───────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("body", [BODY, "A new text of the note."], ids=["same-text", "new-text"])
@pytest.mark.parametrize("applied", [True, False], ids=["after-accept", "before-accept"])
def test_the_same_note_written_again_is_accepted(
    reader: FakeValkey, applied: bool, body: str
) -> None:
    """The new entry waits for its review as a private one, also when the text is the deleted
    one."""
    _seed(reader)
    _delete()
    if applied:
        _accept()

    assert _add(body).status == "pending"
    assert _accept()[-1] == ("add", "accepted")

    entry = _entry(reader)
    assert (entry["body"], entry["state"]) == (body, "active")
    assert (entry["visibility"], entry["review_state"]) == ("private", "pending_review")
    assert not {"ended_by", "invalid_at"} & set(entry)


def test_a_note_that_was_deleted_two_times_stays_deleted(reader: FakeValkey) -> None:
    """Delete, write again and delete again, all before one accept step."""
    before = _seed(reader)
    _delete()
    _add()

    _delete()

    assert _accept() == [("tombstone", "accepted")]
    assert _entry(reader) == before | DELETED


# ── the order and the other proposals ─────────────────────────────────────────────────────


def test_a_tombstone_goes_before_older_proposals_of_a_full_scope(
    reader: FakeValkey, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_BRAIN_ENTRIES_REPO_MAX", "1")
    _seed(reader)
    _add(note="older note")
    _delete(now=NOW + timedelta(minutes=5))

    assert _accept() == [("tombstone", "accepted"), ("add", "refused")]


def _verdict(op: str) -> ProposeResult:
    request = ProposalRequest(op, "", REPO, identifier=NOTE, target_rev=rev_of(BODY))
    return propose(CURATOR_CALLER, request, now=NOW)


def _curator_text(_op: str) -> ProposeResult:
    request = ProposalRequest(
        "update", "insight", REPO, "Budget", "A text of the curator.", NOTE, sources=("gh:a/b#1",)
    )
    return propose(CURATOR_CALLER, request, now=NOW)


@pytest.mark.parametrize(
    ("op", "send"), [("publish", _verdict), ("restore", _verdict), ("update", _curator_text)]
)
def test_a_waiting_proposal_of_the_curator_goes_with_the_note(
    reader: FakeValkey, op: str, send: Callable[[str], ProposeResult]
) -> None:
    """It was made for the entry before its end, so it must not bring the note back."""
    before = _seed(reader, visibility="private", review_state="pending_review")
    assert send(op).status == "pending"
    _delete()

    assert _accept() == [("tombstone", "accepted"), (op, "refused")]
    assert _entry(reader) == before | DELETED
    assert reader.hgetall(CURATOR_PENDING) == {}


@pytest.mark.parametrize("op", ["approve", "publish", "refuse"])
def test_an_entry_that_ended_gets_no_approval(reader: FakeValkey, op: str) -> None:
    """A review can judge the entry just before its end, and send its verdict after it."""
    _seed(reader, visibility="private", review_state="pending_review")
    _delete()
    _accept()
    ended = _entry(reader)
    _verdict(op)

    (decision,) = accept_proposals(REPO, NOW)

    assert decision.reason == "the verdict does not fit its entry: state"
    assert _entry(reader) == ended


def test_a_curator_can_restore_a_deleted_note_as_private(reader: FakeValkey) -> None:
    """A wrong tombstone is reversible while the entry is in the store."""
    before = _seed(reader)
    _delete()
    _accept()

    _verdict("restore")

    assert _accept() == [("restore", "accepted")]
    assert _entry(reader) == before | {"visibility": "private", "updated_at": NOW_TEXT}


def test_a_tombstone_keeps_a_stronger_deny(reader: FakeValkey) -> None:
    """A purge that ran while the tombstone waited refuses the note for ever."""
    _seed(reader)
    _delete()
    reader.hset(DENY, NOTE, json.dumps({"reason": "purged", "rev": ""}))

    _accept()

    assert json.loads(reader.hget(DENY, NOTE) or "{}")["reason"] == "purged"
    assert _entry(reader)["state"] == "retired"


def test_one_tombstone_applies_once(reader: FakeValkey) -> None:
    """Two runs hold the same pending record."""
    _seed(reader)
    _delete()
    ((_, raw),) = reader.hgetall(PENDING).items()

    first = write_entries([json.loads(raw)], now=NOW)
    second = write_entries([json.loads(raw)], now=NOW + timedelta(hours=1))

    assert [out.status for out in first + second] == ["written", "skipped"]
    assert (_entry(reader)["updated_at"], reader.hget(REVS, REPO)) == (NOW_TEXT, "1")


# ── mode plan and the log ─────────────────────────────────────────────────────────────────


def test_a_plan_run_names_the_tombstone_and_changes_nothing(
    reader: FakeValkey,
    roadmap_state_valkey: Any,
    caplog: pytest.LogCaptureFixture,
    otlp: FakeCollector,
) -> None:
    before = _seed(reader)
    _delete()

    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.brain"):
        result = brain_upkeep.run_proposals(REPO, mode="plan", tier=roadmap_state_valkey, now=NOW)

    lines = [json.loads(r.getMessage()) for r in caplog.records if "brain_plan" in r.getMessage()]
    assert [(x["op"], x["identifier"], x["scope"], x["verdict"]) for x in lines] == [
        ("tombstone", NOTE, REPO, "accept")
    ]
    assert (result.proposals_accepted, result.proposals_refused) == (1, 0)
    assert _entry(reader) == before
    assert (reader.hgetall(DENY), reader.hgetall(REVS)) == ({}, {})
    (record,) = [json.loads(raw) for raw in reader.hgetall(PENDING).values()]
    assert (record["op"], record["planned_verdict"]) == ("tombstone", "accept")
    outcomes = {a["outcome"]: v for a, v in otlp.points(BRAIN_PROPOSALS_TOTAL.name)}
    assert outcomes == {"planned_accept": 1.0}


def test_a_plan_run_refuses_the_tombstone_of_an_entry_that_another_client_took(
    reader: FakeValkey,
) -> None:
    _seed(reader)
    _delete()
    _seed(reader, provenance={"client": "ws-2"})

    (planned,) = plan_proposals(REPO, NOW)

    assert (planned.verdict, planned.reason) == ("refuse", "the client has no such entry")


def test_no_log_line_holds_the_text_of_a_deleted_note(
    reader: FakeValkey, caplog: pytest.LogCaptureFixture
) -> None:
    _seed(reader)
    with caplog.at_level(logging.DEBUG, logger="devops_cli"):
        _delete()
        _accept()

    assert NOTE in caplog.text
    assert BODY not in caplog.text
    assert "Token budget" not in caplog.text
