"""What `devops roadmap sweep` and `devops roadmap metrics` do when one part of a run fails: the
other rows and repositories still get their work, and the run ends with status 1 (#11128).

Each test runs the command in process. The rows of the sweep are stubs, and `run_due_jobs` runs
them, so an error of a row arrives as the command gets it in a sweep pod.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta
from types import SimpleNamespace
from typing import Any

import pytest

from devops_cli.exceptions import (
    GitHubOperationError,
    ServiceStatusError,
    SharedStateUnavailableError,
)
from devops_cli.exceptions.git import GitHubUnauthenticatedError
from devops_cli.exceptions.valkey import ValkeyConnectionError
from devops_cli.roadmap import run as run_mod
from devops_cli.roadmap import shared_state, sweep
from devops_cli.roadmap.planned import PlannedChanges
from devops_cli.roadmap.run import JobOutcome, JobRow
from devops_cli.roadmap.stage.stage import raise_for_failed
from devops_cli.roadmap.status_sync import sync_statuses
from devops_cli.roadmap.stores import store as store_mod
from devops_cli.roadmap.stores.store import ItemField
from devops_cli.telemetry import service_status
from devops_cli.telemetry.instruments import ROADMAP_SWEEP_LAST_SUCCESS_TIMESTAMP
from tests.support.fakes.otlp import FakeCollector
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore

pytestmark = pytest.mark.usefixtures("keyring_store", "roadmap_store")

FIRST, SECOND = "example/first", "example/second"
ROWS = ("watch", "implement", "stage")
REFUSED = GitHubOperationError("HTTP 403 on the patch of a Workflow")

type RowFaults = dict[tuple[str, str], Exception]


@pytest.fixture(autouse=True)
def two_repositories(config: Callable[..., Any]) -> None:
    config(service={"repos": [FIRST, SECOND]})


@pytest.fixture
def faults() -> RowFaults:
    """The error that a row of a repository raises, by the repository and the row."""
    return {}


@pytest.fixture
def started(monkeypatch: pytest.MonkeyPatch, faults: RowFaults) -> list[tuple[str, str]]:
    """Each row that a sweep started, by its repository and its name, in order. The sweep has the
    three rows of `ROWS`, and each one is due in each run."""
    seen: list[tuple[str, str]] = []

    def runner(name: str) -> Callable[..., JobOutcome]:
        def run(*, repo: str, **_: Any) -> JobOutcome:
            seen.append((repo, name))
            if (repo, name) in faults:
                raise faults[repo, name]
            return JobOutcome()

        return run

    rows = tuple(
        JobRow(name=name, interval=timedelta(0), runner=runner(name), first_run_due=True)
        for name in ROWS
    )
    monkeypatch.setattr(sweep, "SWEEP_ROWS", rows)
    return seen


@pytest.fixture
def emitted(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """The source of each status that the metrics job sent. Both pages answer."""
    sources: list[str] = []
    monkeypatch.setattr(service_status, "fetch_github_status", lambda: SimpleNamespace(ok=True))
    monkeypatch.setattr(service_status, "fetch_cloudflare_status", lambda: SimpleNamespace(ok=True))
    monkeypatch.setattr(
        service_status, "emit_service_status_telemetry", lambda _status, src: sources.append(src)
    )
    return sources


@pytest.fixture
def collected(monkeypatch: pytest.MonkeyPatch, faults: RowFaults) -> list[str]:
    """Each repository whose metrics the job started to collect."""
    seen: list[str] = []

    def collect(_store: object, *, repo: str, **_: Any) -> JobOutcome:
        seen.append(repo)
        if (repo, "metrics") in faults:
            raise faults[repo, "metrics"]
        return JobOutcome()

    monkeypatch.setattr(run_mod, "_run_metrics_adapter", collect)
    return seen


def _unanswered() -> SharedStateUnavailableError:
    """The error of a coordination key that Valkey did not answer for."""
    try:
        with shared_state._fails_closed("the record lock"):
            raise ValkeyConnectionError("timed out after 2 s")
    except SharedStateUnavailableError as error:
        return error


def _ended(caplog: pytest.LogCaptureFixture) -> list[str]:
    """The part that ended the run early, of each warning of the sweep module, in order."""
    return [
        record.getMessage().partition(" ended the run early: ")[0]
        for record in caplog.records
        if record.name == sweep.__name__ and record.levelname == "WARNING"
    ]


def _swept(otlp: FakeCollector) -> list[str]:
    """The repositories that sent a sweep success time."""
    points = otlp.points(ROADMAP_SWEEP_LAST_SUCCESS_TIMESTAMP.name)
    return [str(attributes["repo"]) for attributes, _value in points]


# ── The sweep ─────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "error", [REFUSED, ValueError("a fault of the row")], ids=["domain", "unexpected"]
)
def test_one_failed_row_leaves_the_other_rows_and_repositories_their_work(
    cli: Callable[..., Any],
    started: list[tuple[str, str]],
    faults: RowFaults,
    error: Exception,
    otlp: FakeCollector,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The row `implement` of the first repository fails. Each other due row of both repositories
    runs, the log names the row and its repository, and the command ends with status 1. Only the
    second repository sends a success time, because the first sweep is not complete."""
    faults[FIRST, "implement"] = error

    result = cli("roadmap", "sweep")

    assert result.exit_code == 1, result.output
    assert started == [(repo, row) for repo in (FIRST, SECOND) for row in ROWS]
    assert _swept(otlp) == [SECOND]
    (record,) = [r for r in caplog.records if r.name == sweep.__name__ and r.levelname == "ERROR"]
    assert f"row implement of {FIRST}" in record.getMessage()
    assert (
        f"Swept {FIRST}: ran=2" in result.output,
        f"Swept {SECOND}: ran=3" in result.output,
    ) == (
        True,
        True,
    )


def test_a_row_that_gets_no_answer_from_valkey_ends_the_run_with_status_75(
    cli: Callable[..., Any],
    started: list[tuple[str, str]],
    faults: RowFaults,
    otlp: FakeCollector,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The error arrives inside the `RoadmapRunError` of the round. No other row starts, and the
    engine runs the sweep again for the status 75. The log names the row and its repository, and
    then the sweep that the row ended."""
    faults[FIRST, "implement"] = _unanswered()

    result = cli("roadmap", "sweep")

    assert (result.exit_code, started) == (75, [(FIRST, "watch"), (FIRST, "implement")])
    assert _swept(otlp) == []
    assert _ended(caplog) == [f"The row implement of {FIRST}", f"The sweep of {FIRST}"]


def test_an_item_write_that_gets_no_answer_from_valkey_ends_the_run_with_status_75(
    cli: Callable[..., Any],
    started: list[tuple[str, str]],
    monkeypatch: pytest.MonkeyPatch,
    roadmap_store: InMemoryRoadmapStore,
    otlp: FakeCollector,
) -> None:
    """The Status sync of the row `implement` writes its items one after the other. The record lock
    gets no answer in the first write, so no later item and no other row starts."""
    for _ in range(2):
        number = roadmap_store.seed_issue(
            "fix(roadmap): sync the Status",
            labels=("type/bug",),
            fields={ItemField.PRIORITY: "P2-Medium", ItemField.STATUS: "Planned"},
        )
        item = roadmap_store.item(number)
        assert item is not None
        roadmap_store.set_marks(item, {ItemField.STATUS: "Planned"})
    roadmap_store.fail_write(write="set_field", error=_unanswered())
    before = len(roadmap_store.writes)

    def sync(*, store: Any, repo: str, **_: Any) -> JobOutcome:
        started.append((repo, "implement"))
        synced = sync_statuses(store, repo=repo, planned=PlannedChanges("main", {}, {}))
        raise_for_failed(synced.failed)
        return JobOutcome()

    watch, _implement, stage = sweep.SWEEP_ROWS
    row = JobRow(name="implement", interval=timedelta(0), runner=sync, first_run_due=True)
    monkeypatch.setattr(sweep, "SWEEP_ROWS", (watch, row, stage))

    result = cli("roadmap", "sweep")

    assert (result.exit_code, started) == (75, [(FIRST, "watch"), (FIRST, "implement")])
    assert len(roadmap_store.writes) - before == 1
    assert _swept(otlp) == []


def test_a_refused_identity_ends_the_run_at_the_row_that_found_it(
    cli: Callable[..., Any],
    started: list[tuple[str, str]],
    faults: RowFaults,
    otlp: FakeCollector,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """GitHub refuses each later request too, so no other row starts. The log names the row and
    its repository, and then the sweep that the row ended."""
    faults[FIRST, "implement"] = GitHubUnauthenticatedError("HTTP 401")

    result = cli("roadmap", "sweep")

    assert (result.exit_code, started) == (1, [(FIRST, "watch"), (FIRST, "implement")])
    assert _swept(otlp) == []
    assert _ended(caplog) == [f"The row implement of {FIRST}", f"The sweep of {FIRST}"]


def test_a_repository_that_the_sweep_cannot_open_leaves_the_others_their_work(
    cli: Callable[..., Any],
    started: list[tuple[str, str]],
    monkeypatch: pytest.MonkeyPatch,
    otlp: FakeCollector,
    caplog: pytest.LogCaptureFixture,
) -> None:
    opened = store_mod.get_roadmap_store

    def open_store(repo: str, **options: Any) -> Any:
        if repo == FIRST:
            raise REFUSED
        return opened(repo, **options)

    monkeypatch.setattr(store_mod, "get_roadmap_store", open_store)

    result = cli("roadmap", "sweep")

    assert (result.exit_code, started) == (1, [(SECOND, row) for row in ROWS])
    assert _swept(otlp) == [SECOND]
    assert f"sweep of {FIRST}" in caplog.text


# ── The metrics job ───────────────────────────────────────────────────────────


def test_a_failed_status_page_leaves_the_other_page_and_the_metrics_their_work(
    cli: Callable[..., Any],
    emitted: list[str],
    collected: list[str],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    def fail() -> object:
        raise ServiceStatusError("HTTP request failed")

    monkeypatch.setattr(service_status, "fetch_github_status", fail)

    result = cli("roadmap", "metrics")

    assert (result.exit_code, emitted, collected) == (1, ["cloudflare"], [FIRST, SECOND])
    assert "status page github" in caplog.text


def test_a_repository_whose_metrics_fail_leaves_the_next_one_its_metrics(
    cli: Callable[..., Any],
    emitted: list[str],
    collected: list[str],
    faults: RowFaults,
    caplog: pytest.LogCaptureFixture,
) -> None:
    faults[FIRST, "metrics"] = REFUSED

    result = cli("roadmap", "metrics")

    assert (result.exit_code, emitted) == (1, ["github", "cloudflare"])
    assert collected == [FIRST, SECOND]
    assert f"metrics of {FIRST}" in caplog.text
    assert "Metrics collected for 1 repo(s)" in result.output


def test_metrics_that_get_no_answer_from_valkey_end_the_run_with_status_75(
    cli: Callable[..., Any],
    emitted: list[str],
    collected: list[str],
    faults: RowFaults,
    caplog: pytest.LogCaptureFixture,
) -> None:
    faults[FIRST, "metrics"] = _unanswered()

    result = cli("roadmap", "metrics")

    assert (result.exit_code, collected) == (75, [FIRST])
    assert _ended(caplog) == [f"The metrics of {FIRST}"]
