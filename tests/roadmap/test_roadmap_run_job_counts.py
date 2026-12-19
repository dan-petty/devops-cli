"""The job counter of each row of a lane: a success, an error and a stop count under their own row
(#3495).
"""

from __future__ import annotations

import logging
from pathlib import Path
from types import MappingProxyType

import pytest

from devops_cli.ai.client.models import AIClientError
from devops_cli.config.constants import CONST_SERVICE_METRIC_JOBS
from devops_cli.exceptions import (
    GitNetworkError,
    RoadmapRunError,
    ServiceStoppingError,
    SharedStateUnavailableError,
    ended_by_stop,
)
from devops_cli.roadmap import run
from devops_cli.roadmap.failure import FailureClass
from devops_cli.roadmap.run import (
    JobOutcome,
    ScopedUpdate,
    build_stub_table,
    run_scoped_update,
    service_jobs,
)
from devops_cli.roadmap.service_stop import begin_service_stop, reset_service_stop
from devops_cli.telemetry.metrics import GLOBAL_METRICS
from devops_cli.telemetry.severity import Severity
from tests.support.roadmap_run import (
    NOW,
    POLL,
    REPO,
    labeled_changes,
    make_candidates,
    serve_over,
    service_github,
    webhook_delivery,
)

pytestmark = pytest.mark.usefixtures("keyring_store")

LANE = "metrics"
"""The lane of the row `metrics`, whose job the tests run with a table of two rows (#5553)."""


def _job_count(
    lane: str, row: str, result: str, severity: str | None = None, klass: str | None = None
) -> float:
    """The value of the job counter of the row `row` of `lane` under `result`, for the one
    `severity` and the one class or, with none, for all of them (#10631, #10640)."""
    return sum(
        GLOBAL_METRICS.get_counter(
            CONST_SERVICE_METRIC_JOBS,
            labels={
                "repo": REPO,
                "lane": lane,
                "row": row,
                "result": result,
                "severity": level,
                "class": name,
            },
        )
        for level in ([severity] if severity else [s.value for s in Severity])
        for name in ([klass] if klass else ["none", *(c.value for c in FailureClass)])
    )


@pytest.mark.usefixtures("roadmap_bot")
def test_each_row_of_a_lane_counts_its_own_job(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A row that ends counts one job of the job counter under its own row and result, so a lane
    with one row that fails counts that row as an error and the other row as a success (#3495)."""
    GLOBAL_METRICS.reset()
    github = service_github(labeled_changes(2, "alice"))
    serve_over(tmp_path, monkeypatch, github, stamped=False)

    def fails(**_: object) -> JobOutcome:
        raise RuntimeError("the implement job failed")

    table = build_stub_table({"metrics": lambda **_: JobOutcome(), "implement": fails})
    with pytest.raises(RoadmapRunError) as raised:
        service_jobs(tmp_path)[LANE](POLL, table=table)
    assert list(raised.value.failed_jobs) == ["implement"]

    assert (
        _job_count(LANE, "metrics", "success"),
        _job_count(LANE, "implement", "error"),
    ) == (1, 1)


@pytest.mark.usefixtures("roadmap_bot")
def test_a_row_that_the_stop_of_the_service_ends_counts_as_stopped(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A stop is no failure of the row (#2753), so the row counts under `stopped` and the job
    failure alert does not read it (#3495)."""
    GLOBAL_METRICS.reset()
    github = service_github(labeled_changes(2, "alice"))
    serve_over(tmp_path, monkeypatch, github, stamped=False)

    def stops(**_: object) -> JobOutcome:
        raise ServiceStoppingError("the Service is stopping")

    table = build_stub_table({"metrics": lambda **_: JobOutcome(), "implement": stops})
    with pytest.raises(RoadmapRunError) as ended:
        service_jobs(tmp_path)[LANE](POLL, table=table)

    assert (
        list(ended.value.failed_jobs),
        _job_count(LANE, "implement", "stopped"),
        _job_count(LANE, "implement", "error"),
    ) == (["implement"], 1, 0)


@pytest.mark.usefixtures("roadmap_bot")
def test_a_row_that_a_shared_state_outage_ends_counts_as_held_and_not_as_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A Valkey outage is no defect of a row: the row counts under `held`, so the job failure
    alert does not read it as an error (#10638)."""
    GLOBAL_METRICS.reset()
    github = service_github(labeled_changes(2, "alice"))
    serve_over(tmp_path, monkeypatch, github, stamped=False)

    def unavailable(**_: object) -> JobOutcome:
        raise SharedStateUnavailableError("valkey-roadmap does not answer")

    table = build_stub_table({"metrics": lambda **_: JobOutcome(), "implement": unavailable})
    with pytest.raises(RoadmapRunError) as ended:
        service_jobs(tmp_path)[LANE](POLL, table=table)

    assert (
        list(ended.value.failed_jobs),
        _job_count(LANE, "implement", "held"),
        _job_count(LANE, "implement", "error"),
    ) == (["implement"], 1, 0)


@pytest.mark.usefixtures("roadmap_bot")
def test_no_row_starts_once_the_service_stops_and_the_next_round_runs_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The stop of the Service falls in the first row. The round starts no next row and ends with
    the stop, so the row that did not start counts no job and no failure, stays due, and the
    round of the next pod runs it (#4485)."""
    GLOBAL_METRICS.reset()
    github = service_github(labeled_changes(2, "alice"))
    serve_over(tmp_path, monkeypatch, github, stamped=False)
    ran: list[str] = []

    def stops(**_: object) -> JobOutcome:
        ran.append("metrics")
        begin_service_stop()
        return JobOutcome()

    def implement(**_: object) -> JobOutcome:
        ran.append("implement")
        return JobOutcome()

    table = build_stub_table({"metrics": stops, "implement": implement})
    with pytest.raises(ServiceStoppingError) as ended:
        service_jobs(tmp_path)[LANE](POLL, table=table)
    counted = [_job_count(LANE, "implement", result) for result in ("success", "error", "stopped")]
    reset_service_stop()
    service_jobs(tmp_path)[LANE](POLL, table=table)

    assert (ended_by_stop(ended.value), counted, ran) == (
        True,
        [0, 0, 0],
        ["metrics", "implement"],
    )


@pytest.mark.parametrize(
    ("raised", "result"),
    [
        (RuntimeError("the store failed"), "error"),
        (ServiceStoppingError("the Service is stopping"), "stopped"),
    ],
)
def test_a_scoped_update_that_raises_counts_under_the_result_of_its_error(
    raised: Exception, result: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A scoped update counts as a row does: a stop under `stopped`, a failure under `error`."""
    GLOBAL_METRICS.reset()

    def failing_runner(*_args: object, **_kwargs: object) -> JobOutcome:
        raise raised

    monkeypatch.setattr(
        run,
        "SCOPED_UPDATES",
        MappingProxyType(
            {("pull_request", "synchronize"): ScopedUpdate(job="watch", runner=failing_runner)}
        ),
    )
    store, _, _ = make_candidates(1)
    with pytest.raises(type(raised)) as ended:
        run_scoped_update(
            webhook_delivery("synchronize", 1, event="pull_request"),
            store,
            data_dir=tmp_path,
            now=NOW,
        )

    assert (ended.value, _job_count("watch", "watch", result)) == (raised, 1)


@pytest.mark.usefixtures("roadmap_bot")
@pytest.mark.parametrize(
    ("raised", "result", "severity", "klass"),
    [
        (None, "success", "ok", "none"),
        ("warns", "success", "warning", "none"),
        (ServiceStoppingError("the Service is stopping"), "stopped", "handled_error", "none"),
        (SharedStateUnavailableError("the store is down"), "held", "handled_error", "none"),
        (GitNetworkError("the remote hung up"), "error", "handled_error", "network"),
        (AIClientError("the model call timed out"), "error", "handled_error", "provider"),
        (RuntimeError("the row broke"), "error", "unhandled_error", "ci_infra"),
    ],
)
def test_a_row_counts_its_severity_beside_its_result(
    raised: Exception | str | None,
    result: str,
    severity: str,
    klass: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A row that ends clean is `ok`, one that logged a WARNING is `warning`, a designed failure and
    a stop are `handled_error`, and any other exception is `unhandled_error` (#10631)."""
    GLOBAL_METRICS.reset()
    github = service_github(labeled_changes(2, "alice"))
    serve_over(tmp_path, monkeypatch, github, stamped=False)

    def row(**_: object) -> JobOutcome:
        if raised == "warns":
            logging.getLogger("tests.row").warning("The cache is cold.")
        elif isinstance(raised, Exception):
            raise raised
        return JobOutcome()

    table = build_stub_table({"metrics": lambda **_: JobOutcome(), "implement": row})
    try:
        service_jobs(tmp_path)[LANE](POLL, table=table)
    except RoadmapRunError:
        pass

    assert _job_count(LANE, "implement", result, severity, klass) == 1
    assert _job_count(LANE, "implement", result) == 1


@pytest.mark.parametrize(
    ("raised", "severity"),
    [
        (ServiceStoppingError("the Service is stopping"), "handled_error"),
        (RuntimeError("the store failed"), "unhandled_error"),
    ],
)
def test_a_scoped_update_counts_its_severity(
    raised: Exception, severity: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A scoped update that raises counts the severity of its error as a row does (#10631)."""
    GLOBAL_METRICS.reset()

    def failing_runner(*_args: object, **_kwargs: object) -> JobOutcome:
        raise raised

    monkeypatch.setattr(
        run,
        "SCOPED_UPDATES",
        MappingProxyType(
            {("pull_request", "synchronize"): ScopedUpdate(job="watch", runner=failing_runner)}
        ),
    )
    store, _, _ = make_candidates(1)
    with pytest.raises(type(raised)) as ended:
        run_scoped_update(
            webhook_delivery("synchronize", 1, event="pull_request"),
            store,
            data_dir=tmp_path,
            now=NOW,
        )

    result = "stopped" if isinstance(raised, ServiceStoppingError) else "error"
    assert (ended.value, _job_count("watch", "watch", result, severity)) == (raised, 1)
