"""The result lines of the rows that `devops roadmap sweep` runs (#11250).

The container `main` of a sweep pod keeps the stderr of the command, and the job grades read the
log of that container. A record that only the OpenTelemetry handler takes is in no container log,
so each test reads the stderr of the command and not `caplog`.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
from fakeredis import FakeServer, FakeValkey

from devops_cli.roadmap import sweep
from devops_cli.roadmap.job_grade_report import GradeWindow, grade_report
from devops_cli.roadmap.shared_state import SENTINEL_KEY
from tests.support.fakes.http import WebFake
from tests.support.fakes.loki import LokiFake
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.roadmap_job_grades import ARGO_STEP_STREAM, LOKI_URL
from tests.support.roadmap_job_result import result_lines

pytestmark = pytest.mark.usefixtures("keyring_store", "shared_valkey", "roadmap_state_valkey")

REPO = "example/app"
# The labels of the records that the OpenTelemetry handler of a sweep pod sends.
OTEL_STREAM = {"k8s_cluster_name": "example", "service_name": "roadmap-sweep"}


def test_the_grade_counts_the_result_of_a_sweep_row_once(
    cli: Callable[..., Any],
    config: Callable[..., Any],
    roadmap_store: InMemoryRoadmapStore,
    valkey_server: FakeServer,
    web: WebFake,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The row `retitle` checks one item in the process of the sweep. Its line is in the log of
    the container `main` and in the OpenTelemetry stream, and the report counts one attempt."""
    config(service={"repos": [REPO]})
    FakeValkey(server=valkey_server).set(SENTINEL_KEY, "1")
    roadmap_store.seed_issue("fix(roadmap): sync the Status", labels=("type/bug",))
    row = next(row for row in sweep.SWEEP_ROWS if row.name == "retitle")
    monkeypatch.setattr(sweep, "SWEEP_ROWS", (row,))

    result = cli("roadmap", "sweep", "--skip-if-paused")

    assert result.exit_code == 0, result.output
    exported = result_lines(caplog)
    loki = LokiFake()
    loki.push(ARGO_STEP_STREAM, *result.stderr.splitlines())
    loki.push(OTEL_STREAM, *exported)
    loki.serve(web)
    report = grade_report(GradeWindow.D7, None, LOKI_URL)
    assert len(exported) == 1
    assert {(row.job, row.repo): row.all_attempts for row in report.workflows if row.repo} == {
        ("retitle", REPO): 1
    }
