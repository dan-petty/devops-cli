"""The ledger of failed rounds: what a record holds, how a restart loads it and when a suspended
row runs again (#981).
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fakeredis import FakeServer

from devops_cli.config.constants import CONST_SERVICE_FAILURES_FILENAME
from devops_cli.exceptions import (
    GitOperationError,
    RoadmapRunError,
)
from devops_cli.roadmap.failure import FailureClass, retry_after
from devops_cli.roadmap.run import (
    NO_MODEL_ROWS,
    FailureLedger,
    JobOutcome,
    run_due_jobs,
)
from devops_cli.telemetry.instruments import (
    SERVICE_JOB_RETRY_AFTER_SECONDS,
    SERVICE_JOB_SUSPENDED,
)
from tests.support.fakes.otlp import FakeCollector, gauge_value
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.fakes.valkey import valkey_client_on
from tests.support.roadmap_run import NOW, POLL_KEY, REPO, lane_table

pytestmark = pytest.mark.usefixtures("keyring_store")


def test_a_ledger_record_with_an_implement_entry_loads_and_keeps_the_row_suspended_on_its_lane(
    seeded_store: InMemoryRoadmapStore, tmp_path: Path, otlp: FakeCollector
) -> None:
    """The ledger keys an entry by the repository and the job, so a record has no lane to move.
    A record whose `implement` entry reached the limit loads, shows the row suspended, and keeps
    the row from running in a status-lane round of the same input (#2757)."""
    record = tmp_path / CONST_SERVICE_FAILURES_FILENAME
    calls: list[str] = []

    def failing(**_: Any) -> JobOutcome:
        calls.append("implement")
        raise GitOperationError("The Kubernetes API refused the call.")

    def round_of(at: datetime) -> tuple[str, ...]:
        return run_due_jobs(
            REPO,
            seeded_store,
            batch={POLL_KEY: 1},
            table=lane_table(NO_MODEL_ROWS, implement=failing),
            data_dir=tmp_path,
            now=at,
            failures=FailureLedger(record=record),
        )

    for step in range(FailureLedger().limit):
        with pytest.raises(RoadmapRunError) as raised:
            round_of(NOW + timedelta(minutes=step))
        assert raised.value.error_code == "DEVOPS_CLI_ERROR"
    kept = json.loads(record.read_text(encoding="utf-8"))
    suspended_labels = {"repo": REPO, "row": "implement", "class": "ci_infra"}
    otlp.clear()

    # A restart: a new ledger reads the record, and the round of the same input runs no row.
    round_of(NOW + timedelta(minutes=10))
    loaded = gauge_value(otlp, SERVICE_JOB_SUSPENDED.name, suspended_labels)

    assert (
        [entry[:3] for entry in kept],
        calls,
        loaded,
    ) == ([[REPO, "implement", FailureLedger().limit]], ["implement"] * FailureLedger().limit, 1.0)


def test_the_ledger_record_holds_the_causes_and_a_restart_loads_them(tmp_path: Path) -> None:
    """The causes of the failed rounds survive a restart of the Service (#3493)."""
    record = tmp_path / CONST_SERVICE_FAILURES_FILENAME
    ledger = FailureLedger(record=record)
    ledger.failed(REPO, "stage", "input", "provider", NOW)
    ledger.failed(REPO, "stage", "input", "plan_defect", NOW)

    reloaded = FailureLedger(record=record)

    assert (
        json.loads(record.read_text(encoding="utf-8")),
        reloaded.causes(REPO, "stage"),
    ) == (
        [[REPO, "stage", 2, "input", ["provider", "plan_defect"], None]],
        ("provider", "plan_defect"),
    )


def test_a_ledger_record_in_the_old_format_loads_with_unknown_causes(tmp_path: Path) -> None:
    """A record that an earlier version wrote has no causes: each failed round reads `unknown`
    (#3493)."""
    record = tmp_path / CONST_SERVICE_FAILURES_FILENAME
    record.write_text(json.dumps([[REPO, "stage", 3, "input"]]), encoding="utf-8")

    ledger = FailureLedger(limit=3, record=record)

    assert (ledger.suspended(REPO, "stage", "input", NOW), ledger.causes(REPO, "stage")) == (
        True,
        ("unknown",) * 3,
    )
    ledger.failed(REPO, "stage", "other", "provider", NOW)
    assert FailureLedger(record=record).causes(REPO, "stage") == ("provider",)


def test_a_suspended_implement_row_runs_again_on_a_later_poll_round_when_the_fault_is_fixed(
    seeded_store: InMemoryRoadmapStore, tmp_path: Path
) -> None:
    """The status lane reads no issue change, so a poll round brings no new input by itself. A row
    suspended by a fault that is fixed runs again at its retry time, with no new input (#2757, #9203)."""
    calls: list[str] = []
    fixed = {"yes": False}

    def implement(**_: Any) -> JobOutcome:
        calls.append("implement")
        if not fixed["yes"]:
            raise GitOperationError("The Kubernetes API refused the call.")
        return JobOutcome()

    failures = FailureLedger()

    def round_of(at: datetime) -> tuple[str, ...]:
        return run_due_jobs(
            REPO,
            seeded_store,
            batch={POLL_KEY: 1},
            table=lane_table(NO_MODEL_ROWS, implement=implement),
            data_dir=tmp_path,
            now=at,
            failures=failures,
        )

    for step in range(failures.limit):
        with pytest.raises(RoadmapRunError) as raised:
            round_of(NOW + timedelta(minutes=step))
        assert raised.value.error_code == "DEVOPS_CLI_ERROR"
    same_hour = round_of(NOW + timedelta(minutes=10))
    fixed["yes"] = True
    later = round_of(NOW + timedelta(hours=1, minutes=10))

    assert (same_hour, later, len(calls)) == (
        ("recover", "task", "watch", "retitle", "open", "redeliver"),
        (
            "recover",
            "task",
            "metrics",
            "implement",
            "watch",
            "retitle",
            "stage",
            "cleanup",
            "open",
            "release_comments",
            "redeliver",
            "incident",
            "inherit",
            "github_status",
            "cloudflare_status",
        ),
        failures.limit + 1,
    )


@pytest.fixture
def two_pods(tmp_path: Path, otlp: FakeCollector) -> tuple[FailureLedger, FailureLedger]:
    """The ledgers of two row pods over one store. The first suspended the row `implement` with the
    class `ci_infra`, and the second has empty memory."""
    server = FakeServer()
    record = tmp_path / CONST_SERVICE_FAILURES_FILENAME
    first = FailureLedger(limit=2, record=record, client=valkey_client_on(server))
    second = FailureLedger(limit=2, record=record, client=valkey_client_on(server))
    for _ in range(2):
        first.failed(REPO, "implement", "input", FailureClass.CI_INFRA.value, NOW)
    return first, second


def _implement_gauges(otlp: FakeCollector) -> dict[str, list[tuple[str, float]]]:
    """The class and the value of each exported point of the two gauges of the ledger."""
    points = {
        gauge.name: otlp.points(gauge.name)
        for gauge in (SERVICE_JOB_SUSPENDED, SERVICE_JOB_RETRY_AFTER_SECONDS)
    }
    assert {(labels["repo"], labels["row"]) for of in points.values() for labels, _ in of} == {
        (REPO, "implement")
    }
    return {name: [(labels["class"], value) for labels, value in of] for name, of in points.items()}


def test_a_new_ledger_sends_the_reset_of_the_class_of_a_success(
    two_pods: tuple[FailureLedger, FailureLedger], otlp: FakeCollector
) -> None:
    """A success clears the entry of the first pod: the second pod reads the class of the old entry
    before it clears it, and sends 0 for that class (#11126)."""
    _, second = two_pods
    before = _implement_gauges(otlp)
    otlp.clear()

    second.succeeded(REPO, "implement")

    wait = retry_after(FailureClass.CI_INFRA.value).total_seconds()
    assert (
        before[SERVICE_JOB_SUSPENDED.name][-1],
        before[SERVICE_JOB_RETRY_AFTER_SECONDS.name][-1],
    ) == (("ci_infra", 1.0), ("ci_infra", wait))
    assert _implement_gauges(otlp) == {
        SERVICE_JOB_SUSPENDED.name: [("ci_infra", 0.0)],
        SERVICE_JOB_RETRY_AFTER_SECONDS.name: [("ci_infra", 0.0)],
    }


def test_a_new_ledger_sends_the_reset_of_the_class_that_goes(
    two_pods: tuple[FailureLedger, FailureLedger], otlp: FakeCollector
) -> None:
    """A failure of another class in the second pod sends 0 for the class of the old entry, whose
    series would keep the 1 of the first pod (#11126)."""
    _, second = two_pods
    otlp.clear()

    second.failed(REPO, "implement", "input", FailureClass.PROVIDER.value, NOW)

    wait = retry_after(FailureClass.PROVIDER.value).total_seconds()
    assert _implement_gauges(otlp) == {
        SERVICE_JOB_SUSPENDED.name: [("ci_infra", 0.0), ("provider", 1.0)],
        SERVICE_JOB_RETRY_AFTER_SECONDS.name: [("ci_infra", 0.0), ("provider", wait)],
    }
