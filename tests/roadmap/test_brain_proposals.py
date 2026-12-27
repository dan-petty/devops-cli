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


def test_a_record_of_a_newer_schema_stays_for_a_newer_release(reader: FakeValkey) -> None:
    """The accept step does not decide, delete or write a record whose schema it does not read."""
    sent = _propose()
    record = json.loads(reader.hget(PENDING, sent.id) or "{}")
    reader.hset(PENDING, sent.id, json.dumps(record | {"schema": brain_store.SCHEMA + 1}))

    assert accept_proposals(REPO, NOW) == ()
    assert reader.hlen(PENDING) == 1
    assert reader.exists(ENTRIES) == 0


def test_a_proposal_that_another_writer_took_first_is_left_out(
    reader: FakeValkey, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The pending field is gone when the writer function runs, so no decision and no entry."""
    _propose()
    stale = brain_proposals.pending_proposals(REPO)
    reader.delete(PENDING)
    monkeypatch.setattr(brain_proposals, "pending_proposals", lambda scope: stale)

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
