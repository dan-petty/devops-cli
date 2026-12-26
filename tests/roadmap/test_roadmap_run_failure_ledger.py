"""The ledger of failed rounds: what an entry of `valkey-roadmap` holds, how a new pod reads it and
when a suspended row runs again (#981).
"""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fakeredis import FakeServer

from devops_cli.exceptions import (
    GitOperationError,
    RoadmapRunError,
    SharedStateUnavailableError,
)
from devops_cli.github.repo_ref import RepoRef
from devops_cli.roadmap.failure import FailureClass, retry_after
from devops_cli.roadmap.run import (
    NO_MODEL_ROWS,
    FailureLedger,
    JobOutcome,
    run_due_jobs,
)
from devops_cli.roadmap.state_stores import read_failure_entry
from devops_cli.telemetry.instruments import (
    SERVICE_JOB_RETRY_AFTER_SECONDS,
    SERVICE_JOB_SUSPENDED,
)
from tests.support.fakes.otlp import FakeCollector, gauge_value
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.fakes.valkey import valkey_client_on
from tests.support.roadmap_run import NOW, POLL_KEY, REPO, lane_table

pytestmark = pytest.mark.usefixtures("keyring_store")


def test_an_implement_entry_keeps_the_row_suspended_for_a_new_pod(
    seeded_store: InMemoryRoadmapStore, tmp_path: Path, otlp: FakeCollector
) -> None:
    """Each round has the ledger of a new pod over one store. The entry of `implement` that reached
    the limit shows the row suspended, and keeps the row from running in a round of the same input
    (#2757)."""
    client = valkey_client_on(FakeServer())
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
            failures=FailureLedger(client=client),
        )

    for step in range(FailureLedger().limit):
        with pytest.raises(RoadmapRunError) as raised:
            round_of(NOW + timedelta(minutes=step))
        assert raised.value.error_code == "DEVOPS_CLI_ERROR"
    rounds, *_ = read_failure_entry(client, REPO, "implement")
    suspended_labels = {"repo": REPO, "row": "implement", "class": "ci_infra"}
    otlp.clear()

    # A new pod reads the entry, and the round of the same input runs no row.
    round_of(NOW + timedelta(minutes=10))
    loaded = gauge_value(otlp, SERVICE_JOB_SUSPENDED.name, suspended_labels)

    assert (
        rounds,
        calls,
        loaded,
    ) == (FailureLedger().limit, ["implement"] * FailureLedger().limit, 1.0)


@pytest.mark.parametrize("fails", [True, False], ids=["failed_row", "successful_row"])
def test_a_ledger_write_that_fails_ends_the_round_with_status_75(
    seeded_store: InMemoryRoadmapStore, tmp_path: Path, fails: bool
) -> None:
    """A write of the ledger that the store does not answer is not silent: the round ends with the
    error that names the ledger, and the engine starts the sweep again (#11758)."""
    server = FakeServer()

    def lose_the_store(**_: Any) -> JobOutcome:
        server.connected = False
        if fails:
            raise GitOperationError("The Kubernetes API refused the call.")
        return JobOutcome()

    with pytest.raises(SharedStateUnavailableError, match="the failure ledger") as raised:
        run_due_jobs(
            REPO,
            seeded_store,
            batch={POLL_KEY: 1},
            table=lane_table(NO_MODEL_ROWS, recover=lose_the_store),
            data_dir=tmp_path,
            now=NOW,
            failures=FailureLedger(client=valkey_client_on(server)),
        )

    assert raised.value.exit_code == 75


def test_a_new_pod_reads_the_causes_of_the_failed_rounds() -> None:
    """The causes of the failed rounds survive the end of a pod (#3493), in their order."""
    server = FakeServer()
    ledger = FailureLedger(client=valkey_client_on(server))
    ledger.failed(REPO, "stage", "input", "provider", NOW)
    ledger.failed(REPO, "stage", "input", "plan_defect", NOW)

    later = FailureLedger(client=valkey_client_on(server))

    assert later.causes(REPO, "stage") == ("provider", "plan_defect")


def test_an_entry_with_no_causes_reads_unknown_for_each_failed_round() -> None:
    """An entry can hold a count and no cause: each failed round then reads `unknown` (#3493)."""
    client = valkey_client_on(FakeServer())
    key = RepoRef(REPO).valkey_key("failures")
    client.execute("HSET", key, "stage", "3", "stage:key", "input")

    ledger = FailureLedger(limit=3, client=client)

    assert (ledger.suspended(REPO, "stage", "input", NOW), ledger.causes(REPO, "stage")) == (
        True,
        ("unknown",) * 3,
    )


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
def two_pods(otlp: FakeCollector) -> tuple[FailureLedger, FailureLedger]:
    """The ledgers of two row pods over one store. The first suspended the row `implement` with the
    class `ci_infra`, and the second has empty memory."""
    server = FakeServer()
    first = FailureLedger(limit=2, client=valkey_client_on(server))
    second = FailureLedger(limit=2, client=valkey_client_on(server))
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
