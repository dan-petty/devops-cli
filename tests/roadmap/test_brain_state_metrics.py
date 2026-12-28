"""The state gauges of the brain endpoint (#9693, decision 11 of #9643).

The store is the in-memory Valkey of the roadmap state. A test writes the hashes that the writer
of #9691 writes, and reads the samples that one cycle of the state loop would send.
"""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any

import pytest

from devops_cli.github.repo_ref import RepoRef
from devops_cli.roadmap import brain_state_metrics
from devops_cli.roadmap.brain_gate import GateOrigin
from devops_cli.roadmap.brain_store import (
    CURATOR_CALLER,
    WORKSTATION_CALLER,
    Caller,
    ProposalRequest,
    entries_key,
    pending_key,
    propose,
)
from devops_cli.telemetry import instruments
from tests.support.brain_pending import pending_record

if TYPE_CHECKING:
    from devops_cli.valkey.cache import ValkeyCacheTier

pytestmark = pytest.mark.usefixtures("keyring_store")

REPO = "acme/widgets"
NOW = datetime(2026, 12, 21, 12, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _service_repos(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_REPOS", json.dumps([REPO]))


def _entry(identifier: str, **fields: Any) -> dict[str, Any]:
    entry = {
        "identifier": identifier,
        "kind": "insight",
        "state": "active",
        "visibility": "private",
        "review_state": "approved",
        "origin_class": "workstation",
    }
    return entry | fields


def _put(tier: ValkeyCacheTier, key: str, field: str, record: dict[str, Any]) -> None:
    tier.client.execute("HSET", key, field, json.dumps(record))


def _values(name: str) -> dict[tuple[tuple[str, str], ...], float]:
    """The gauge samples of one instrument as `{sorted labels: value}`."""
    return {
        tuple(sorted(attrs.items())): value
        for instrument, value, attrs in brain_state_metrics.collect_state(now=NOW)
        if instrument.name == name
    }


def test_the_entries_gauge_counts_each_label_set(roadmap_state_valkey: ValkeyCacheTier) -> None:
    """One sample for each kind, state, visibility, origin and review state."""
    key = entries_key(REPO)
    _put(roadmap_state_valkey, key, "a", _entry("a"))
    _put(roadmap_state_valkey, key, "b", _entry("b"))
    _put(roadmap_state_valkey, key, "c", _entry("c", kind="lesson", state="stale"))

    found = _values("devops_cli_brain_entries")

    labels = (
        ("kind", "insight"),
        ("origin", "workstation"),
        ("review_state", "approved"),
        ("state", "active"),
        ("visibility", "private"),
    )
    assert found[labels] == 2
    assert sum(found.values()) == 3


def test_the_pending_gauges_give_the_count_and_the_age_of_the_oldest_by_origin(
    roadmap_state_valkey: ValkeyCacheTier,
) -> None:
    """Two workstation proposals, the older one 3 days old, and no job proposal."""
    key = pending_key(GateOrigin.WORKSTATION, REPO)
    for pid, age in {"a" * 16: timedelta(days=3), "b" * 16: timedelta(hours=1)}.items():
        record = pending_record(pid, REPO, created_at=(NOW - age).isoformat())
        _put(roadmap_state_valkey, key, pid, record)

    pending = _values("devops_cli_brain_pending")
    oldest = _values("devops_cli_brain_proposal_oldest_age_seconds")

    assert pending[(("origin", "workstation"),)] == 2
    assert pending[(("origin", "job"),)] == 0
    assert oldest[(("origin", "workstation"),)] == 3 * 86400
    assert oldest[(("origin", "job"),)] == 0


@pytest.mark.usefixtures("roadmap_state_valkey")
def test_the_pending_gauges_take_the_record_of_each_writer() -> None:
    """The gauges read a record with the checks of its own hash, so the record that `propose` writes
    for a workstation, for the curator and for a job is no damage there."""
    request = ProposalRequest("add", "lesson", REPO, title="Title", body="Body", origin_key="a")
    job = Caller(GateOrigin.JOB, "engine-1", scope=REPO, run="run-1")
    for days, caller, sent in (
        (1, WORKSTATION_CALLER, request),
        (2, CURATOR_CALLER, request),
        (3, job, replace(request, topic="check:tests", origin_key="")),
    ):
        assert propose(caller, sent, now=NOW - timedelta(days=days)).status == "pending"

    pending = _values("devops_cli_brain_pending")
    oldest = _values("devops_cli_brain_proposal_oldest_age_seconds")

    ages = {"workstation": 1, "curator": 2, "job": 3}
    assert pending == {(("origin", origin),): 1 for origin in ages}
    assert oldest == {(("origin", origin),): days * 86400 for origin, days in ages.items()}


def test_a_damaged_proposal_is_no_backlog(roadmap_state_valkey: ValkeyCacheTier) -> None:
    """The accept step decides no damaged proposal, so the count and the age leave it out. A record
    of a newer schema waits for a newer release, and it counts."""
    key, old = pending_key(GateOrigin.WORKSTATION, REPO), (NOW - timedelta(days=9)).isoformat()
    first, third = "a" * 16, "c" * 16
    good = pending_record(first, REPO, created_at=(NOW - timedelta(days=1)).isoformat())
    newer = {"schema": 9, "created_at": (NOW - timedelta(days=2)).isoformat()}
    _put(roadmap_state_valkey, key, first, good)
    _put(roadmap_state_valkey, key, "p2", newer)
    _put(roadmap_state_valkey, key, third, pending_record(third, REPO, created_at=old, sources=7))
    _put(roadmap_state_valkey, key, "d" * 16, pending_record(first, REPO, created_at=old))
    for name, raw in {"p5": "[]", "p6": "7" * 5_000, "p7": "[" * 200_000}.items():
        roadmap_state_valkey.client.execute("HSET", key, name, raw)
    # The client reads the byte 0xff in a name as U+FFFD.
    no_text = json.dumps(pending_record("\ufffd", REPO, created_at=old))
    roadmap_state_valkey.client.execute("HSET", key, b"\xff", no_text)

    pending = _values("devops_cli_brain_pending")
    oldest = _values("devops_cli_brain_proposal_oldest_age_seconds")

    assert pending[(("origin", "workstation"),)] == 2
    assert oldest[(("origin", "workstation"),)] == 2 * 86400


def test_the_conflict_gauge_counts_the_active_entries_with_a_conflict_label(
    roadmap_state_valkey: ValkeyCacheTier,
) -> None:
    """Only an active entry that names another entry in `conflict_with` is an open conflict."""
    key = entries_key(REPO)
    _put(roadmap_state_valkey, key, "a", _entry("a", conflict_with=["b"]))
    _put(roadmap_state_valkey, key, "b", _entry("b", conflict_with=["a"], kind="decision"))
    _put(roadmap_state_valkey, key, "c", _entry("c", conflict_with=["a"], state="stale"))
    _put(roadmap_state_valkey, key, "d", _entry("d"))

    found = _values("devops_cli_brain_conflicts_open")

    assert found == {(("kind", "insight"),): 1, (("kind", "decision"),): 1}


def test_the_conflict_gauge_counts_both_entries_of_an_active_pair(
    roadmap_state_valkey: ValkeyCacheTier,
) -> None:
    """An active entry counts only when another active entry of the scope is in its
    `conflict_with`, so both entries of a pair count."""
    key = entries_key(REPO)
    _put(roadmap_state_valkey, key, "a", _entry("a", conflict_with=["b"]))
    _put(roadmap_state_valkey, key, "b", _entry("b", conflict_with=["a"]))

    found = _values("devops_cli_brain_conflicts_open")

    assert found == {(("kind", "insight"),): 2}


@pytest.mark.parametrize(
    "ended",
    [
        pytest.param({"state": "stale"}, id="stale"),
        pytest.param({"state": "retired"}, id="retire"),
        pytest.param({"state": "superseded"}, id="supersede"),
        pytest.param({"state": "retired", "ended_by": "tombstone"}, id="tombstone"),
    ],
)
def test_an_end_op_of_one_entry_clears_the_conflict_gauge(
    roadmap_state_valkey: ValkeyCacheTier, ended: dict[str, Any]
) -> None:
    """An entry that ended is no active peer, so the other entry of the pair counts no conflict.
    The ended record keeps its `conflict_with` label, which a restore needs."""
    key = entries_key(REPO)
    _put(roadmap_state_valkey, key, "a", _entry("a", conflict_with=["b"]))
    _put(roadmap_state_valkey, key, "b", _entry("b", conflict_with=["a"]) | ended)

    found = _values("devops_cli_brain_conflicts_open")
    stored = brain_state_metrics.entries_of(REPO)

    assert found == {(("kind", "insight"),): 0}
    assert (stored["a"]["conflict_with"], stored["b"]["conflict_with"]) == (["b"], ["a"])


def test_a_restore_of_the_ended_entry_reopens_the_conflict_count(
    roadmap_state_valkey: ValkeyCacheTier,
) -> None:
    """A restore sets the state of the ended entry back to active and keeps `conflict_with`, so
    both entries count again."""
    key = entries_key(REPO)
    _put(roadmap_state_valkey, key, "a", _entry("a", conflict_with=["b"]))
    _put(roadmap_state_valkey, key, "b", _entry("b", conflict_with=["a"], state="stale"))
    assert _values("devops_cli_brain_conflicts_open") == {(("kind", "insight"),): 0}

    ended = brain_state_metrics.entries_of(REPO)["b"]
    _put(roadmap_state_valkey, key, "b", ended | {"state": "active"})

    found = _values("devops_cli_brain_conflicts_open")
    stored = brain_state_metrics.entries_of(REPO)

    assert found == {(("kind", "insight"),): 2}
    assert (stored["a"]["conflict_with"], stored["b"]["conflict_with"]) == (["b"], ["a"])


def test_one_active_peer_counts_the_entry(
    roadmap_state_valkey: ValkeyCacheTier,
) -> None:
    """A `conflict_with` label with one active peer and one ended peer counts the entry."""
    key = entries_key(REPO)
    _put(roadmap_state_valkey, key, "a", _entry("a", conflict_with=["b", "c"]))
    _put(roadmap_state_valkey, key, "b", _entry("b", kind="decision"))
    _put(roadmap_state_valkey, key, "c", _entry("c", kind="decision", state="stale"))

    found = _values("devops_cli_brain_conflicts_open")

    assert found == {(("kind", "insight"),): 1, (("kind", "decision"),): 0}


def test_a_kind_with_no_conflict_emits_a_zero_sample(
    roadmap_state_valkey: ValkeyCacheTier,
) -> None:
    """A kind seen in the cycle with no active conflict pair emits 0, so a closed series clears."""
    _put(roadmap_state_valkey, entries_key(REPO), "a", _entry("a"))

    found = _values("devops_cli_brain_conflicts_open")

    assert found == {(("kind", "insight"),): 0}


def test_a_conflict_peer_of_another_scope_does_not_count(
    roadmap_state_valkey: ValkeyCacheTier,
) -> None:
    """The review pairs entries within one scope, so a label that names an entry of another scope
    is no open conflict."""
    _put(roadmap_state_valkey, entries_key(REPO), "a", _entry("a", conflict_with=["b"]))
    _put(roadmap_state_valkey, entries_key("owner"), "b", _entry("b", conflict_with=["a"]))

    found = _values("devops_cli_brain_conflicts_open")

    assert found == {(("kind", "insight"),): 0}


def test_the_review_queue_counts_the_entries_that_wait_and_the_entries_that_are_due(
    roadmap_state_valkey: ValkeyCacheTier,
) -> None:
    """An entry in `pending_review` waits for approval. An active entry past `review_by` is due,
    and a decision and an entry that ended are never due."""
    key = entries_key(REPO)
    past = (NOW - timedelta(days=1)).isoformat()
    _put(roadmap_state_valkey, key, "a", _entry("a", review_state="pending_review"))
    _put(roadmap_state_valkey, key, "b", _entry("b", review_by=past))
    _put(roadmap_state_valkey, key, "c", _entry("c", review_by=past, kind="decision"))
    _put(roadmap_state_valkey, key, "d", _entry("d", review_by=past, state="stale"))

    found = _values("devops_cli_brain_review_queue_depth")

    assert found == {(("class", "approval"),): 1, (("class", "due"),): 1}


def test_the_byte_gauges_follow_the_hashes_and_the_total_is_their_sum(
    roadmap_state_valkey: ValkeyCacheTier,
) -> None:
    """The bytes of each hash kind come from `MEMORY USAGE`, and the total is the sum."""
    _put(roadmap_state_valkey, entries_key(REPO), "a", _entry("a"))

    by_kind = _values("devops_cli_brain_hash_bytes")
    total = _values("devops_cli_brain_hash_total_bytes")

    assert by_kind[(("kind", "entries"),)] > 0
    assert total[()] == sum(by_kind.values())


def test_the_task_gauges_read_the_run_records(roadmap_state_valkey: ValkeyCacheTier) -> None:
    """The mode of a task and the time of its last success come from the `brain-run` record, and
    a `planned` result counts as a success."""
    run = RepoRef(REPO).valkey_key("brain-run", "repair")
    stamp = (NOW - timedelta(hours=5)).isoformat()
    roadmap_state_valkey.client.execute(
        "HSET", run, "task", "repair", "result", "planned", "mode", "plan", "updated_at", stamp
    )

    mode = _values("devops_cli_brain_task_mode")
    success = _values("devops_cli_brain_task_last_success_timestamp_seconds")

    assert mode[(("mode", "plan"), ("task", "repair"))] == 1
    assert success[(("task", "repair"),)] == (NOW - timedelta(hours=5)).timestamp()


def test_a_cycle_sends_each_sample_through_emit(
    roadmap_state_valkey: ValkeyCacheTier, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`publish_state` sends one `emit` for each sample that `collect_state` gives."""
    _put(roadmap_state_valkey, entries_key(REPO), "a", _entry("a"))
    sent: list[tuple[str, float]] = []
    monkeypatch.setattr(
        brain_state_metrics,
        "emit",
        lambda instrument, value, attrs=None: sent.append((instrument.name, value)),
    )

    count = brain_state_metrics.publish_state(now=NOW)

    assert (count, len(sent)) == (len(brain_state_metrics.collect_state(now=NOW)), count)
    assert instruments.BRAIN_HASH_TOTAL_BYTES.name in {name for name, _ in sent}


def test_a_failed_read_keeps_the_last_values_and_counts_no_new_sample(
    roadmap_state_valkey: ValkeyCacheTier, monkeypatch: pytest.MonkeyPatch
) -> None:
    """When the store fails, `publish_state` sends nothing and reports 0, so a gauge keeps its
    last value."""
    from devops_cli.exceptions.roadmap import BrainStoreError

    def fail(*args: Any, **kwargs: Any) -> Any:
        raise BrainStoreError("The store does not answer.")

    monkeypatch.setattr(brain_state_metrics, "entries_of", fail)
    sent: list[str] = []
    monkeypatch.setattr(
        brain_state_metrics,
        "emit",
        lambda instrument, value, attrs=None: sent.append(instrument.name),
    )

    assert (brain_state_metrics.publish_state(now=NOW), sent) == (0, [])


async def test_the_loop_runs_one_cycle_each_interval_and_survives_a_failed_cycle() -> None:
    """The loop calls the cycle, waits the interval through the injected wait, and goes on after
    a cycle that raises."""
    calls: list[int] = []
    waits: list[float] = []

    def cycle() -> int:
        calls.append(1)
        if len(calls) == 1:
            raise OSError("one failed read")
        return 3

    async def wait(seconds: float) -> None:
        waits.append(seconds)
        if len(waits) == 3:
            raise brain_state_metrics.StopLoop

    await brain_state_metrics.state_loop(cycle, interval=60.0, wait=wait)

    assert (len(calls), waits) == (3, [60.0, 60.0, 60.0])
