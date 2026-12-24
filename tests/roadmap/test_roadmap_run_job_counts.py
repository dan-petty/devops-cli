"""The job counter of the roadmap rows (#3495, #10631, #10640, #11126).

Each row that `run_due_jobs` runs sends `devops_cli_service_jobs_total` with its repository, row,
result, severity and failure class. The counter is an `Instrument` of the OTLP export, because no
Prometheus scrapes a row pod.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import pytest

from devops_cli.exceptions import RoadmapRunError, SharedStateUnavailableError
from devops_cli.roadmap.run import JobRow, run_due_jobs
from devops_cli.telemetry.instruments import SERVICE_JOBS_TOTAL
from tests.support.fakes.otlp import FakeCollector, counter_value
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.roadmap_run import NOW, REPO

REPO_DIR = REPO.replace("/", "__")
ROW = "probe"


def _row(runner: Any, name: str = ROW) -> tuple[JobRow, ...]:
    return (JobRow(name=name, interval=None, runner=runner, first_run_due=True),)


def _counts(otlp: FakeCollector) -> dict[str, Any]:
    """The value of each label set of the job counter that the round sent."""
    return {
        tuple(sorted(str(attributes.get(key)) for key in ("result", "severity", "class"))): value
        for attributes, value in otlp.points(SERVICE_JOBS_TOTAL.name)
    }


def test_a_row_counts_its_severity_beside_its_result(
    seeded_store: InMemoryRoadmapStore, tmp_path: Path, otlp: FakeCollector
) -> None:
    """A row that ends with a warning logs it and counts `success` with the severity `warning`; a
    row that ends clean counts `success` with the severity `ok` (#10631)."""

    def warns(**_: Any) -> Any:
        logging.getLogger("devops_cli.roadmap.run").warning("the probe found a slow repository")
        return None

    def quiet(**_: Any) -> None:
        return None

    run_due_jobs(REPO, seeded_store, table=_row(warns), data_dir=tmp_path, now=NOW)
    with_warning = _counts(otlp)
    otlp.clear()
    run_due_jobs(
        REPO,
        seeded_store,
        table=_row(quiet, "second"),
        data_dir=tmp_path,
        now=NOW,
    )

    assert (
        with_warning,
        counter_value(otlp, SERVICE_JOBS_TOTAL.name, {"row": "second", "severity": "ok"}),
    ) == (
        {("none", "success", "warning"): 1.0},
        1.0,
    )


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
