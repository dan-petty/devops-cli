"""The job counter of the roadmap rows (#3495, #10631, #10640, #11126).

Each row that `run_due_jobs` runs sends `devops_cli_service_jobs_total` with its repository, row,
result, severity and failure class. The counter is an `Instrument` of the OTLP export, because no
Prometheus scrapes a row pod.
"""

from __future__ import annotations

import contextlib
import logging
from pathlib import Path
from typing import Any

import pytest

from devops_cli.exceptions import RoadmapRunError, SharedStateUnavailableError
from devops_cli.exceptions.git import GitNetworkError
from devops_cli.roadmap.run import JobRow, run_due_jobs
from devops_cli.telemetry.instruments import SERVICE_JOBS_TOTAL
from tests.support.fakes.otlp import FakeCollector, counter_value
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.roadmap_run import NOW, REPO

ROW = "probe"


def _row(runner: Any) -> tuple[JobRow, ...]:
    return (JobRow(name=ROW, interval=None, runner=runner, first_run_due=True),)


@pytest.mark.parametrize(
    ("ends_with", "result", "severity", "klass"),
    [
        (None, "success", "ok", "none"),
        ("a warning", "success", "warning", "none"),
        (GitNetworkError("the remote hung up"), "error", "handled_error", "network"),
        (RuntimeError("the row broke"), "error", "unhandled_error", "ci_infra"),
    ],
    ids=["clean", "warning", "designed_failure", "other_exception"],
)
def test_a_row_counts_its_severity_beside_its_result(
    ends_with: Exception | str | None,
    result: str,
    severity: str,
    klass: str,
    seeded_store: InMemoryRoadmapStore,
    tmp_path: Path,
    otlp: FakeCollector,
) -> None:
    """A row that ends clean is `ok`, one that logged a WARNING is `warning`, a designed failure is
    `handled_error` with its class, and any other exception is `unhandled_error` (#10631)."""

    def runner(**_: Any) -> None:
        if isinstance(ends_with, Exception):
            raise ends_with
        if ends_with is not None:
            logging.getLogger("devops_cli.roadmap.run").warning("the probe logs %s", ends_with)

    failed = isinstance(ends_with, Exception)
    with pytest.raises(RoadmapRunError) if failed else contextlib.nullcontext():
        run_due_jobs(REPO, seeded_store, table=_row(runner), data_dir=tmp_path, now=NOW)

    assert otlp.points(SERVICE_JOBS_TOTAL.name) == [
        (
            {"repo": REPO, "row": ROW, "result": result, "severity": severity, "class": klass},
            1.0,
        )
    ]


def test_a_row_that_a_shared_state_outage_ends_counts_as_held_and_not_as_error(
    seeded_store: InMemoryRoadmapStore, tmp_path: Path, otlp: FakeCollector
) -> None:
    """A shared-state outage holds the row: the round counts `held` with the severity of a handled
    error and no failure class, not `error` (#10638, #10640)."""

    def fails(**_: Any) -> None:
        raise SharedStateUnavailableError("Valkey is not reachable")

    with pytest.raises(RoadmapRunError, match="Valkey is not reachable"):
        run_due_jobs(REPO, seeded_store, table=_row(fails), data_dir=tmp_path, now=NOW)

    assert (
        counter_value(
            otlp,
            SERVICE_JOBS_TOTAL.name,
            {
                "repo": REPO,
                "row": ROW,
                "result": "held",
                "severity": "handled_error",
                "class": "none",
            },
        )
        == 1.0
    )
    assert (
        counter_value(otlp, SERVICE_JOBS_TOTAL.name, {"repo": REPO, "row": ROW, "result": "error"})
        == 0.0
    )
