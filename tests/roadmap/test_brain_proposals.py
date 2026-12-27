"""The accept step of the project brain in `valkey-roadmap` (#4671, #9691, ADR 0072 item 3).

A proposal waits in the pending hash that `propose` wrote. The accept step decides each pending
`add` and `update` proposal of a scope: a proposal with no source, or with a text that the gate
of #9687 refuses, is refused and its pending field is deleted; any other is written as a durable
entry, with no TTL, in the same transaction that deletes its pending field. A verdict of the curator
has its own tests in `tests/roadmap/test_brain_verdicts.py` (#11728), and each other op waits. The
store is the in-memory Valkey, which a second client reads.
"""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from typing import Any

import pytest
from fakeredis import FakeServer, FakeValkey

from devops_cli.exceptions.roadmap import BrainStoreError
from devops_cli.roadmap import brain_proposals, brain_store
from devops_cli.roadmap.brain_proposals import ProposalState, accept_proposals
from devops_cli.roadmap.brain_store import (
    CURATOR_CALLER,
    WORKSTATION_CALLER,
    ProposalRequest,
    propose,
)

pytestmark = pytest.mark.usefixtures("keyring_store", "roadmap_state_valkey")

REPO = "acme/widgets"
SOURCE = "gh:acme/widgets#7"
NOW = datetime(2026, 12, 16, 6, 0, tzinfo=UTC)
TITLE = "Token budget of the stage plan"
BODY = "The stage plan of item 7 keeps its token budget below 40k."
PENDING = f"roadmap:v1:brain-pending-ws:{REPO}"
ENTRIES = f"roadmap:v1:brain-entries:{REPO}"
NO_SOURCE = "the proposal names no source"
SOURCED = "the proposal names a source"
# The value of a field that a test takes out of a record.
GONE: Any = object()
SENT_BY = {"client": "ws-1", "harness": "devops-cli", "session": "", "adapter": "devops-cli"}


@pytest.fixture(autouse=True)
def _service_repos(monkeypatch: pytest.MonkeyPatch) -> None:
    """The scope of a proposal is a repository of `service.repos`."""
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_REPOS", json.dumps([REPO]))


@pytest.fixture
def reader(valkey_server: FakeServer) -> FakeValkey:
    """A second client of the store that decodes each reply to text."""
    return FakeValkey(server=valkey_server, decode_responses=True)


def _propose(**changes: Any) -> brain_store.ProposeResult:
    """Send one workstation note with the fields of `changes` set."""
    fields: dict[str, Any] = {
        "op": "add",
        "kind": "insight",
        "scope": REPO,
        "title": TITLE,
        "body": BODY,
        "origin_key": "note-1",
        "sources": (SOURCE,),
    }
    return propose(WORKSTATION_CALLER, ProposalRequest(**(fields | changes)), now=NOW)


def test_a_sourced_proposal_is_accepted_with_a_durable_entry_and_no_pending_field(
    reader: FakeValkey,
) -> None:
    """The decision is `accepted`, the entry field holds the body and the link and has no TTL, and
    the pending field is gone."""
    sent = _propose()

    (decision,) = accept_proposals(REPO, NOW)

    assert (decision.state, decision.reason) == (ProposalState.ACCEPTED, SOURCED)
    assert decision.proposal.id == sent.id
    assert reader.hlen(PENDING) == 0
    entry = json.loads(reader.hget(ENTRIES, decision.proposal.identifier) or "{}")
    assert (entry["body"], entry["kind"], entry["links"]) == (
        BODY,
        "insight",
        [{"ref": SOURCE, "checked": False}],
    )
    assert reader.execute_command("HTTL", ENTRIES, "FIELDS", 1, decision.proposal.identifier) == [
        -1
    ]


def test_an_unsourced_proposal_is_refused_with_its_reason_and_its_pending_field_is_deleted(
    reader: FakeValkey,
) -> None:
    """A proposal with no source gets the reason, and the store holds no entry."""
    _propose(sources=())

    (decision,) = accept_proposals(REPO, NOW)

    assert (decision.state, decision.reason) == (ProposalState.REFUSED, NO_SOURCE)
    assert reader.hlen(PENDING) == 0
    assert reader.exists(ENTRIES) == 0


def test_a_pending_text_that_the_gate_refuses_again_is_refused_with_its_rule(
    reader: FakeValkey,
) -> None:
    """A record that an older client wrote with a secret in its body gets the rule of the gate,
    and the reason holds no part of the value."""
    key_id = "AKIA" + "IOSFODNN7EXAMPLE"
    sent = _propose()
    record = json.loads(reader.hget(PENDING, sent.id) or "{}")
    reader.hset(PENDING, sent.id, json.dumps(record | {"body": f"The key {key_id} works."}))

    (decision,) = accept_proposals(REPO, NOW)

    assert (decision.state, decision.reason) == (ProposalState.REFUSED, "secret")
    assert key_id not in json.dumps(decision.value())
    assert reader.hlen(PENDING) == 0
    assert reader.exists(ENTRIES) == 0


def test_a_pending_link_that_cannot_be_read_does_not_stop_the_other_proposals(
    reader: FakeValkey,
) -> None:
    """A record that an older endpoint took with an unreadable link is accepted with its link
    unchecked, and one run decides the proposals before and after it."""
    first, bad, last = (
        _propose(origin_key=f"note-{n}", body=f"{BODY} Note {n}.") for n in range(3)
    )
    record = json.loads(reader.hget(PENDING, bad.id) or "{}")
    link = "url:https://[your-host"
    reader.hset(PENDING, bad.id, json.dumps(record | {"sources": [link]}))

    decisions = accept_proposals(REPO, NOW)

    assert {decision.proposal.id for decision in decisions} == {first.id, bad.id, last.id}
    assert {decision.state for decision in decisions} == {ProposalState.ACCEPTED}
    assert reader.hlen(PENDING) == 0
    entry = json.loads(reader.hget(ENTRIES, record["identifier"]) or "{}")
    assert entry["links"] == [{"ref": link, "checked": False}]


def test_the_decisions_come_oldest_first_and_an_update_changes_its_entry(
    reader: FakeValkey,
) -> None:
    """Two proposals of one note are decided in the order of their time. The update keeps the
    time of the first write."""
    first = _propose()
    accept_proposals(REPO, NOW)
    entry_id = json.loads(reader.hget(ENTRIES, next(iter(reader.hkeys(ENTRIES)))) or "{}")[
        "identifier"
    ]
    created = json.loads(reader.hget(ENTRIES, entry_id) or "{}")["created_at"]
    later = datetime(2026, 12, 17, tzinfo=UTC)
    propose(
        WORKSTATION_CALLER,
        ProposalRequest(
            op="update",
            kind="",
            scope=REPO,
            title="Token budget, again",
            body="It is 50k now.",
            identifier=entry_id,
            sources=(SOURCE,),
        ),
        now=later,
    )

    (decision,) = accept_proposals(REPO, later)

    entry = json.loads(reader.hget(ENTRIES, entry_id) or "{}")
    assert (first.status, decision.state) == ("pending", ProposalState.ACCEPTED)
    assert (entry["body"], entry["kind"], entry["created_at"]) == (
        "It is 50k now.",
        "insight",
        created,
    )
    assert reader.hlen(ENTRIES) == 1


def test_an_update_of_an_entry_that_does_not_exist_is_refused(reader: FakeValkey) -> None:
    """The pending field of an update that names no entry is deleted, with the reason."""
    _propose(op="update", kind="", identifier="f" * 16)

    (decision,) = accept_proposals(REPO, NOW)

    assert decision.state is ProposalState.REFUSED
    assert "does not exist" in decision.reason
    assert reader.hlen(PENDING) == 0


def test_a_proposal_over_the_entry_cap_is_refused_and_its_rev_is_denied_for_capacity(
    reader: FakeValkey, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With a cap of one entry, the second proposal gets the capacity decision, its pending field
    is deleted, and the same text answers `deny:capacity` until its rev changes."""
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_BRAIN_ENTRIES_REPO_MAX", "1")
    _propose()
    accept_proposals(REPO, NOW)
    second = _propose(origin_key="note-2", title="Second")

    (decision,) = accept_proposals(REPO, NOW)

    assert (decision.state, decision.proposal.id) == (ProposalState.REFUSED, second.id)
    assert "no room" in decision.reason
    assert reader.hlen(ENTRIES) == 1
    assert _propose(origin_key="note-2", title="Second").rule == "deny:capacity"
    assert _propose(origin_key="note-2", title="Second", body="A new body.").status == "pending"


def test_an_op_that_is_no_content_and_no_verdict_waits(reader: FakeValkey) -> None:
    """A `wrong` of a workstation and a curator `merge` stay in their pending hashes, and no
    decision names them. `tests/roadmap/test_brain_verdicts.py` holds the verdicts, and
    `tests/roadmap/test_brain_tombstones.py` the tombstone."""
    _propose(op="wrong", kind="", identifier="e" * 16, body="")
    propose(
        CURATOR_CALLER,
        ProposalRequest(op="merge", kind="", scope=REPO, identifier="e" * 16),
        now=NOW,
    )

    decisions = accept_proposals(REPO, NOW)

    assert decisions == ()
    assert reader.hlen(PENDING) == 1
    assert reader.hlen(f"roadmap:v1:brain-pending-curator:{REPO}") == 1


@pytest.mark.parametrize(
    "sources",
    [
        pytest.param({"cited": [SOURCE]}, id="another-form"),
        pytest.param([SOURCE], id="the-form-of-this-release"),
    ],
)
def test_a_record_of_a_newer_schema_stays_for_a_newer_release(
    reader: FakeValkey, caplog: pytest.LogCaptureFixture, sources: Any
) -> None:
    """The accept step does not decide, delete or write a record whose schema it does not read. A
    form that this release does not know is no damage, so no log line names the record."""
    sent = _propose()
    record = json.loads(reader.hget(PENDING, sent.id) or "{}")
    newer = {"schema": brain_store.SCHEMA + 1, "sources": sources}
    reader.hset(PENDING, sent.id, json.dumps(record | newer))

    assert accept_proposals(REPO, NOW) == ()
    assert reader.hlen(PENDING) == 1
    assert reader.exists(ENTRIES) == 0
    assert _left_out(caplog) == []


# ── a damaged record ──────────────────────────────────────────────────────────────────────


def _left_out(caplog: pytest.LogCaptureFixture) -> list[dict[str, Any]]:
    """The log lines about the records that a run left out."""
    lines = [json.loads(r.message) for r in caplog.records if r.name == "devops_cli.roadmap.brain"]
    return [line for line in lines if line["event"] == "brain_left_out"]


def _write(reader: FakeValkey, name: str, changes: dict[str, Any], *, key: str = PENDING) -> str:
    """Write the pending record `name` again with `changes`, as a client of the store can."""
    record = json.loads(reader.hget(key, name) or "{}") | changes
    raw = json.dumps({field: value for field, value in record.items() if value is not GONE})
    reader.hset(key, name, raw)
    return raw


def _assert_only_the_good_ones_are_decided(
    reader: FakeValkey, caplog: pytest.LogCaptureFixture, otlp: Any, bad: str, field: str
) -> None:
    """A plan and an accept run decide the two good proposals and leave the field `bad` of the
    pending hash as it is. Each run counts the good ones only, and writes one line with no text."""
    raw = reader.hget(PENDING, bad)

    planned = brain_proposals.plan_proposals(REPO, NOW)
    decided = accept_proposals(REPO, NOW)

    assert [item.verdict for item in planned] == ["accept", "accept"]
    assert [item.state for item in decided] == [ProposalState.ACCEPTED] * 2
    titles = {json.loads(entry)["title"] for entry in reader.hvals(ENTRIES)}
    assert titles == {"Good 1", "Good 2"}
    assert reader.hgetall(PENDING) == {bad: raw}
    points = otlp.points("devops_cli_brain_proposals_total")
    assert {attrs["outcome"]: value for attrs, value in points if value} == {"accepted": 2.0}
    line = {"event": "brain_left_out", "origin": "workstation", "scope": REPO, "field": field}
    named = {"id": bad if re.fullmatch("[0-9a-f]{16}", bad) else ""}
    assert _left_out(caplog) == [line | named] * 2
    assert "Damaged text" not in caplog.text


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("sources", GONE),
        ("sources", None),
        ("sources", 7),
        ("sources", [7]),
        ("sources", SOURCE),
        ("sources", [SOURCE, None]),
        ("schema", GONE),
        ("schema", True),
        ("identifier", ""),
        ("rev", 7),
        ("rev", "Damaged text"),
        ("op", None),
        ("created_at", "Damaged text"),
        ("created_at", "2026-12-16T06:00:00.0000000000000"),
        ("created_at", "2026-12-16\ud83d06:00:00"),
        ("kind", GONE),
        ("kind", 7),
        ("title", GONE),
        ("title", None),
        ("body", GONE),
        ("body", ["Damaged text"]),
        ("body", "\ud800"),
        ("author", GONE),
        ("author", 7),
        ("author", "ws-2"),
        ("provenance", GONE),
        ("provenance", None),
        ("provenance", "Damaged text"),
        ("provenance", {"Damaged text": 7}),
        ("provenance", SENT_BY | {"harness": "Damaged text"}),
        ("provenance", SENT_BY | {"adapter": "damaged"}),
        ("provenance", SENT_BY | {"session": "damaged"}),
        ("provenance", SENT_BY | {"later": "damaged"}),
        ("gate_private", GONE),
        ("gate_private", "Damaged text"),
        ("marks", GONE),
        ("marks", None),
        ("marks", [7]),
        ("marks", ["Damaged text"]),
        ("security", "Damaged text"),
        ("valid_from", None),
        ("valid_from", "2026-12-16\ud83d06:00:00"),
        ("valid_from", "2026-12-16\n06:00:00"),
        ("review_by", "Damaged text"),
        ("review_by", "2026-12-16\ud83d06:00:00"),
        ("target_rev", 7),
        ("other", 7),
        ("other_rev", 7),
        ("topic", 7),
        ("variants", 7),
        ("id", "e" * 16),
        ("scope", "acme/other"),
        ("origin_class", GONE),
        ("origin_class", "Damaged text"),
        ("origin_class", "curator"),
    ],
)
def test_a_damaged_record_between_two_good_ones_is_left_out(
    reader: FakeValkey, caplog: pytest.LogCaptureFixture, otlp: Any, field: str, value: Any
) -> None:
    """A record with a field that `propose` does not write in this form gets no decision, and the
    two good ones get theirs. The log names the field and holds no text of the record."""
    _propose(title="Good 1")
    bad = _propose(origin_key="note-2", title="Damaged text").id
    _propose(origin_key="note-3", title="Good 2")
    _write(reader, bad, {field: value})

    _assert_only_the_good_ones_are_decided(reader, caplog, otlp, bad, field)


@pytest.mark.parametrize(
    "raw",
    ["Damaged text", '"Damaged text"', "[]", "[" * 200_000],
    ids=["no-json", "text", "list", "deep"],
)
def test_a_field_that_holds_no_record_is_left_out(
    reader: FakeValkey, caplog: pytest.LogCaptureFixture, otlp: Any, raw: str
) -> None:
    """A field with no JSON object gets no decision. Its name is no id, so the log does not
    print it."""
    _propose(title="Good 1")
    _propose(origin_key="note-3", title="Good 2")
    reader.hset(PENDING, "Damaged text", raw)

    _assert_only_the_good_ones_are_decided(reader, caplog, otlp, "Damaged text", "")


@pytest.mark.parametrize("op", ["record", "tombstone"])
def test_an_op_of_a_workstation_under_another_origin_is_left_out(
    reader: FakeValkey, caplog: pytest.LogCaptureFixture, otlp: Any, op: str
) -> None:
    """The writer raises for this op of a curator. A record of the workstation hash that names the
    curator does not come to it."""
    _propose(title="Good 1")
    bad = _propose(origin_key="note-2", title="Damaged text").id
    _propose(origin_key="note-3", title="Good 2")
    _write(reader, bad, {"op": op, "origin_class": "curator"})

    _assert_only_the_good_ones_are_decided(reader, caplog, otlp, bad, "origin_class")


def test_a_time_with_no_zone_is_a_time_in_utc(reader: FakeValkey) -> None:
    """A record with such a time is no damage, and the oldest proposal is still the first."""
    zoned = [_propose(origin_key=f"note-{n}", title=f"Good {n}").id for n in (1, 3)]
    bare = _propose(origin_key="note-2", title="Good 2").id
    times = ("2026-12-15T06:00:00+00:00", "2026-12-15T07:00:00", "2026-12-15T10:00:00+02:00")
    for name, time in zip((zoned[0], bare, zoned[1]), times, strict=True):
        _write(reader, name, {"created_at": time})

    decisions = accept_proposals(REPO, NOW)

    assert [item.proposal.title for item in decisions] == ["Good 1", "Good 2", "Good 3"]
    assert decisions[1].proposal.created_at == datetime(2026, 12, 15, 7, tzinfo=UTC)


def test_a_scope_in_capitals_reads_the_records_of_the_repository(
    reader: FakeValkey, caplog: pytest.LogCaptureFixture
) -> None:
    """`service.repos` can name a repository in capitals, and a record holds its name in small
    letters."""
    _propose(title="Good 1")
    bad = _propose(origin_key="note-2", title="Damaged text").id
    _write(reader, bad, {"kind": 7})

    (decision,) = accept_proposals(REPO.upper(), NOW)

    assert decision.state is ProposalState.ACCEPTED
    assert [line["scope"] for line in _left_out(caplog)] == [REPO]
    assert reader.execute_command("HTTL", PENDING, "FIELDS", 1, bad) != [-1]


def test_the_accept_step_gives_a_damaged_record_the_end_of_a_proposal(reader: FakeValkey) -> None:
    """`propose` writes a field that ends after 45 days, and a plain `HSET` one with no end. An
    accept run gives a damaged field that end, unless it ends before it. A plan run changes none."""

    def ends(key: str, *names: str) -> list[int]:
        found: list[int] = reader.execute_command("HTTL", key, "FIELDS", len(names), *names)
        return found

    hour, propose_end, years = 3_600, 45 * 86_400, 3_650 * 86_400
    curator = brain_store.pending_key(brain_store.GateOrigin.CURATOR, REPO)
    none, short, long, newer = (_propose(origin_key=f"note-{n}").id for n in range(4))
    for name in (none, short, long):
        _write(reader, name, {"kind": 7})
    _write(reader, newer, {"schema": brain_store.SCHEMA + 1})
    reader.execute_command("HEXPIRE", PENDING, hour, "FIELDS", 1, short)
    reader.execute_command("HEXPIRE", PENDING, years, "FIELDS", 1, long)
    reader.hset(curator, "Damaged text", "[]")

    brain_proposals.plan_proposals(REPO, NOW)
    planned = ends(PENDING, none, short, long)
    accept_proposals(REPO, NOW)

    assert planned == pytest.approx([-1, hour, years], abs=5)
    accepted = ends(PENDING, none, short, long)
    assert accepted == pytest.approx([propose_end, hour, propose_end], abs=5)
    assert ends(PENDING, newer) == [-1]
    assert ends(curator, "Damaged text") == pytest.approx([propose_end], abs=5)


def test_a_record_with_the_id_of_another_one_does_not_delete_it(reader: FakeValkey) -> None:
    """A record with no source, and with the id of a good proposal, is refused under its own id
    only. So the good proposal is decided."""
    good = _propose(title="Good 1").id
    bad = _propose(origin_key="note-2", sources=()).id
    _write(reader, bad, {"id": good, "created_at": "2026-01-01T00:00:00+00:00"})

    (decision,) = accept_proposals(REPO, NOW)

    assert (decision.proposal.id, decision.state) == (good, ProposalState.ACCEPTED)
    assert reader.hkeys(PENDING) == [bad]


def test_a_verdict_that_names_a_decision_is_refused_and_stops_no_other(reader: FakeValkey) -> None:
    """`propose` refuses a `retire` with the kind `decision`, and the writer raises for it. The
    accept step refuses one that a client wrote into the hash, and decides the next proposal."""
    _propose()
    (first,) = accept_proposals(REPO, NOW)
    name, key = first.proposal.identifier, f"roadmap:v1:brain-pending-curator:{REPO}"
    verdict = ProposalRequest(op="retire", kind="", scope=REPO, identifier=name)
    sent = propose(CURATOR_CALLER, verdict, now=datetime(2026, 12, 15, tzinfo=UTC))
    _write(reader, sent.id, {"kind": "decision"}, key=key)
    _propose(origin_key="note-2", title="Good 2")

    refused, accepted = accept_proposals(REPO, NOW)

    assert refused.reason == "the verdict does not fit its entry: decision"
    assert (refused.state, accepted.state) == (ProposalState.REFUSED, ProposalState.ACCEPTED)
    assert reader.exists(key) == 0
    assert json.loads(reader.hget(ENTRIES, name) or "{}")["state"] == "active"


def test_a_proposal_that_another_writer_took_first_is_left_out(
    reader: FakeValkey, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The pending field is gone when the writer function runs, so no decision and no entry."""
    _propose()
    stale = brain_proposals.pending_proposals(REPO)
    reader.delete(PENDING)
    monkeypatch.setattr(brain_proposals, "pending_proposals", lambda scope, **_: stale)

    assert accept_proposals(REPO, NOW) == ()
    assert reader.exists(ENTRIES) == 0


def test_the_owner_scope_is_decided_like_a_repository(reader: FakeValkey) -> None:
    """A proposal of the owner scope is written in `roadmap:v1:brain-entries`."""
    _propose(scope="owner")

    (decision,) = accept_proposals("owner", NOW)

    assert decision.state is ProposalState.ACCEPTED
    assert reader.hlen("roadmap:v1:brain-entries") == 1
    assert reader.hlen("roadmap:v1:brain-pending-ws") == 0


def test_a_store_that_does_not_answer_raises_an_error(valkey_server: FakeServer) -> None:
    """A decision that cannot read its pending hash raises `BrainStoreError`, and never returns an
    empty result."""
    valkey_server.connected = False

    with pytest.raises(BrainStoreError, match="brain store failed HSCAN"):
        accept_proposals(REPO, NOW)


def test_plan_proposals_decides_each_proposal_and_writes_nothing(reader: FakeValkey) -> None:
    """A plan names the verdict, the support and the reason of each proposal and leaves the store
    as it was: both pending fields stay, and no entry or event exists."""
    _propose()
    _propose(origin_key="note-2", title="Unsourced", sources=())

    planned = brain_proposals.plan_proposals(REPO, NOW)

    by_verdict = {item.verdict: item for item in planned}
    assert set(by_verdict) == {"accept", "refuse"}
    assert by_verdict["accept"].support == 1
    assert by_verdict["accept"].reason == SOURCED
    assert by_verdict["accept"].proposal.rev
    assert by_verdict["refuse"].reason == NO_SOURCE
    assert reader.hlen(PENDING) == 2
    assert reader.exists(ENTRIES) == 0
    assert reader.keys("roadmap:v1:brain-events:*") == []


def test_plan_proposals_refuses_a_proposal_over_the_entry_cap(
    reader: FakeValkey, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With a cap of one entry, a plan refuses the second proposal for capacity and writes no
    entry."""
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_BRAIN_ENTRIES_REPO_MAX", "1")
    _propose()
    accept_proposals(REPO, NOW)
    _propose(origin_key="note-2", title="Second")

    (planned,) = brain_proposals.plan_proposals(REPO, NOW)

    assert (planned.verdict, planned.outcome) == ("refuse", "planned_refused_cap")
    assert "no room" in planned.reason
    assert reader.hlen(ENTRIES) == 1


def test_the_accept_step_counts_each_outcome(reader: FakeValkey, otlp: Any) -> None:
    """Mode `on` counts an accepted proposal and a refused proposal with no source."""
    _propose()
    accept_proposals(REPO, NOW)
    _propose(origin_key="note-2", title="Unsourced", sources=())
    accept_proposals(REPO, NOW)

    points = otlp.points("devops_cli_brain_proposals_total")
    outcomes = {attrs["outcome"]: value for attrs, value in points}
    assert outcomes["accepted"] == 1.0
    assert outcomes["refused_no_source"] == 1.0


def test_the_accept_step_counts_a_gate_refusal(reader: FakeValkey, otlp: Any) -> None:
    """A pending text that the gate refuses again counts under `refused_gate`."""
    key_id = "AKIA" + "IOSFODNN7EXAMPLE"
    sent = _propose()
    record = json.loads(reader.hget(PENDING, sent.id) or "{}")
    reader.hset(PENDING, sent.id, json.dumps(record | {"body": f"The key {key_id} works."}))
    accept_proposals(REPO, NOW)

    points = otlp.points("devops_cli_brain_proposals_total")
    outcomes = {attrs["outcome"]: value for attrs, value in points}
    assert outcomes["refused_gate"] == 1.0


def test_a_cap_refusal_counts_in_mode_on(
    reader: FakeValkey, monkeypatch: pytest.MonkeyPatch, otlp: Any
) -> None:
    """A refusal at the entry cap counts under `refused_cap`."""
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_BRAIN_ENTRIES_REPO_MAX", "1")
    _propose()
    accept_proposals(REPO, NOW)
    _propose(origin_key="note-2", title="Second")
    accept_proposals(REPO, NOW)

    points = otlp.points("devops_cli_brain_proposals_total")
    cap = [value for attrs, value in points if attrs["outcome"] == "refused_cap"]
    assert cap == [1.0]


def test_a_plan_cap_refusal_counts_planned_refused_cap(
    reader: FakeValkey, monkeypatch: pytest.MonkeyPatch, otlp: Any
) -> None:
    """A plan run that refuses a proposal for capacity counts `planned_refused_cap`."""
    from devops_cli.roadmap import brain_upkeep

    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_BRAIN_ENTRIES_REPO_MAX", "1")
    _propose()
    accept_proposals(REPO, NOW)
    _propose(origin_key="note-2", title="Second")

    brain_upkeep.run_proposals(REPO, mode="plan", now=NOW)

    outcomes = {
        attrs["outcome"]: value for attrs, value in otlp.points("devops_cli_brain_proposals_total")
    }
    assert outcomes["planned_refused_cap"] == 1.0


def test_the_decision_prints_as_json_with_ids_and_no_text(reader: FakeValkey) -> None:
    """`value()` gives the ids, the op, the author and the state, and none of the text."""
    _propose()

    (decision,) = accept_proposals(REPO, NOW)

    value = decision.value()
    assert value["state"] == "accepted"
    assert set(value["proposal"]) == {
        "id",
        "identifier",
        "op",
        "kind",
        "scope",
        "author",
        "created_at",
        "origin_class",
    }
    assert value["proposal"]["author"] == "ws-1"
    assert TITLE not in json.dumps(value)
    assert BODY not in json.dumps(value)
