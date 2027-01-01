"""The three guards that stop the work of `devops roadmap sweep` and `devops roadmap metrics`: the
halt of a refused identity, the maintenance pause and the lost sweep lock (#11130). An outage of
GitHub stops no work: it changes only the exit status of the sweep (#12219).

Each test runs the command in process against the in-memory `valkey-roadmap`. The rows of the sweep
are stubs that send one GitHub request, and the metrics of a repository send one too, so a test
counts the requests of a run at the GitHub fake.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any

import pytest
from fakeredis import FakeServer, FakeValkey

from devops_cli.commands import roadmap_jobs
from devops_cli.github.session import get_github_session
from devops_cli.roadmap import job_launcher, pause, sweep
from devops_cli.roadmap import run as run_mod
from devops_cli.roadmap.intake_submit import submit_batch_intake
from devops_cli.roadmap.review_row import ReviewDue, run_review_round
from devops_cli.roadmap.run import JobOutcome, JobRow
from devops_cli.roadmap.shared_state import SENTINEL_KEY
from devops_cli.telemetry import service_status
from devops_cli.telemetry.instruments import ROADMAP_SWEEP_LAST_SUCCESS_TIMESTAMP
from tests.support.fakes.github import GitHubApiFake, github_json
from tests.support.fakes.otlp import FakeCollector

pytestmark = pytest.mark.usefixtures(
    "keyring_store", "roadmap_store", "shared_valkey", "roadmap_state_valkey"
)

FIRST, SECOND = "example/first", "example/second"
ROWS = ("watch", "implement", "stage")
INSTALLATION = 4563
HALT_KEY = f"roadmap:v1:halt:{INSTALLATION}"
RUNS = pytest.mark.parametrize("command", ["sweep", "metrics"])

type Cli = Callable[..., Any]
type RowActions = dict[tuple[str, str], Callable[[], object]]


@pytest.fixture(autouse=True)
def store(config: Callable[..., Any], valkey_server: FakeServer) -> FakeValkey:
    """`valkey-roadmap` as a sweep pod finds it, for two repositories of one installation."""
    config(
        service={
            "repos": [FIRST, SECOND],
            "github_app": {"installation_ids": {"example": INSTALLATION}, "slug": "example-app"},
        },
        roadmap={"review": {"mode": "on"}},
    )
    reader = FakeValkey(server=valkey_server, decode_responses=True)
    reader.set(SENTINEL_KEY, "1")
    return reader


@pytest.fixture(autouse=True)
def github(github_api: GitHubApiFake) -> GitHubApiFake:
    for repo in (FIRST, SECOND):
        github_api.route("GET", f"/repos/{repo}", github_json({"full_name": repo}))
    return github_api


@pytest.fixture
def actions() -> RowActions:
    """What a row of a repository does after its GitHub request, by the repository and the row."""
    return {}


@pytest.fixture(autouse=True)
def started(monkeypatch: pytest.MonkeyPatch, actions: RowActions) -> list[tuple[str, str]]:
    """Each row that a run started, by its repository and its name, in order."""
    seen: list[tuple[str, str]] = []

    def work(repo: str, name: str) -> JobOutcome:
        seen.append((repo, name))
        get_github_session().rest("GET", f"/repos/{repo}")
        if (action := actions.get((repo, name))) is not None:
            action()
        return JobOutcome()

    def row(name: str) -> JobRow:
        return JobRow(
            name=name,
            interval=timedelta(0),
            runner=lambda *, repo, **_: work(repo, name),
            first_run_due=True,
        )

    monkeypatch.setattr(sweep, "SWEEP_ROWS", tuple(row(name) for name in ROWS))
    monkeypatch.setattr(
        run_mod, "_run_metrics_adapter", lambda _store, *, repo, **_: work(repo, "metrics")
    )
    for source in ("github", "cloudflare"):
        monkeypatch.setattr(
            service_status, f"fetch_{source}_status", lambda: SimpleNamespace(ok=True)
        )
    monkeypatch.setattr(service_status, "emit_service_status_telemetry", lambda *_: None)
    return seen


def _pause() -> str:
    """Set the maintenance pause for one hour, and give its end time."""
    now = datetime.now(UTC)
    return pause.format_utc_iso(
        pause.pause_service((now + timedelta(hours=1)).isoformat(), now=now)
    )


def _errors(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.levelname == "ERROR"]


# ── The halt of a refused identity ────────────────────────────────────────────


@pytest.mark.parametrize(
    ("command", "seen"),
    [("sweep", [(FIRST, "watch")]), ("metrics", [(FIRST, "metrics")])],
)
def test_an_http_401_writes_the_halt_and_ends_the_run(
    cli: Cli,
    github: GitHubApiFake,
    store: FakeValkey,
    started: list[tuple[str, str]],
    caplog: pytest.LogCaptureFixture,
    command: str,
    seen: list[tuple[str, str]],
) -> None:
    """GitHub answers the first request with 401. No other row and no other repository starts, the
    halt has the identity and the repository, and one error line names both."""
    github.route("GET", f"/repos/{FIRST}", github_json({"message": "Bad credentials"}, status=401))

    result = cli("roadmap", command)

    assert (result.exit_code, started) == (1, seen)
    record = json.loads(str(store.get(HALT_KEY)))
    assert (record["identity"], record["repo"]) == ("example-app[bot]", FIRST)
    (line,) = _errors(caplog)
    assert ("example-app[bot]" in line, FIRST in line, "roadmap halt" in line) == (True,) * 3


@RUNS
def test_an_error_that_refuses_no_identity_writes_no_halt(
    cli: Cli,
    github: GitHubApiFake,
    store: FakeValkey,
    monkeypatch: pytest.MonkeyPatch,
    started: list[tuple[str, str]],
    command: str,
) -> None:
    """A halt stops the installation until a person removes it. A failure of the first repository
    that is no refused identity fails the run, and the second repository still gets its work."""
    answer = github_json({"message": "Not Found"}, status=404)
    github.route("GET", f"/repos/{FIRST}", answer)
    prepare = roadmap_jobs._sweep_repository

    def _read_first(target: str, *rest: Any) -> Any:
        get_github_session().rest("GET", f"/repos/{target}")
        return prepare(target, *rest)

    monkeypatch.setattr(roadmap_jobs, "_sweep_repository", _read_first)

    result = cli("roadmap", command)

    assert (result.exit_code, store.get(HALT_KEY)) == (1, None)
    assert (SECOND, "metrics" if command == "metrics" else "watch") in started


@RUNS
def test_a_run_during_a_halt_sends_no_github_request_until_a_person_clears_it(
    cli: Cli,
    github: GitHubApiFake,
    valkey_server: FakeServer,
    store: FakeValkey,
    started: list[tuple[str, str]],
    otlp: FakeCollector,
    caplog: pytest.LogCaptureFixture,
    command: str,
) -> None:
    """The run with the halt ends with status 0, names each repository in one line and sends no
    success time. The same run after the clear does the work of both repositories."""
    store.set(HALT_KEY, '{"repo": "example/first"}')

    halted = cli("roadmap", command)

    assert (halted.exit_code, github.requested, started) == (0, [], [])
    lines = [r.getMessage() for r in caplog.records if HALT_KEY in r.getMessage()]
    assert [FIRST in lines[0], SECOND in lines[1], len(lines)] == [True, True, 2]
    assert otlp.points(ROADMAP_SWEEP_LAST_SUCCESS_TIMESTAMP.name) == []

    assert cli("roadmap", "halt", "--clear", "--confirm").exit_code == 0
    cleared = cli("roadmap", command)

    rows = ROWS if command == "sweep" else ("metrics",)
    assert cleared.exit_code == 0, cleared.output
    assert started == [(repo, row) for repo in (FIRST, SECOND) for row in rows]
    assert len(github.requested) == len(started)


def test_a_halt_that_starts_during_a_sweep_stops_the_next_repository(
    cli: Cli,
    valkey_server: FakeServer,
    store: FakeValkey,
    actions: RowActions,
    started: list[tuple[str, str]],
) -> None:
    """Another pod gets the refusal while this sweep runs its first repository."""
    actions[FIRST, "stage"] = lambda: store.set(HALT_KEY, "{}")

    result = cli("roadmap", "sweep")

    assert (result.exit_code, started) == (0, [(FIRST, row) for row in ROWS])


# ── A store with no sentinel ──────────────────────────────────────────────────


def test_a_sweep_of_a_store_with_no_sentinel_sends_no_success_time(
    cli: Cli, store: FakeValkey, started: list[tuple[str, str]], otlp: FakeCollector
) -> None:
    """The outage of #9468: the store runs and has lost its sentinel. The sweep starts no row and
    sends no success time, which is what `RoadmapSweepStalled` reads."""
    store.delete(SENTINEL_KEY)

    result = cli("roadmap", "sweep")

    assert (result.exit_code, started) == (75, [])
    assert otlp.points(ROADMAP_SWEEP_LAST_SUCCESS_TIMESTAMP.name) == []


# ── The maintenance pause ─────────────────────────────────────────────────────


@pytest.fixture
def creates(actions: RowActions, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """The names of the units that the row `stage` of the first repository creates: a batch intake
    Workflow and a review Job, through the functions that the rows use."""
    names: list[str] = []
    jobs = SimpleNamespace(
        list_workflows=lambda _labels: (),
        create_workflow=lambda workflow, **_: names.append(workflow["metadata"]["name"]),
        cronjob=lambda _template: {},
        create=lambda _args, *, name, **_: names.append(name) or name,
    )
    monkeypatch.setattr(job_launcher, "_options", lambda *_: {})
    due = ReviewDue(pull=9, item=7, head="a" * 40)

    def create() -> None:
        submit_batch_intake(FIRST, jobs=jobs)  # type: ignore[arg-type]
        run_review_round(FIRST, [due], jobs=jobs)  # type: ignore[arg-type]

    actions[FIRST, "stage"] = create
    return names


@pytest.mark.parametrize("event", ["", "issues.labeled"], ids=["scheduled", "webhook"])
def test_a_pause_set_between_two_rows_stops_the_units_and_no_row(
    cli: Cli,
    actions: RowActions,
    creates: list[str],
    started: list[tuple[str, str]],
    otlp: FakeCollector,
    event: str,
) -> None:
    """The row `watch` sets the pause. The row `stage` still runs, creates 0 Jobs and 0 Workflows,
    and fails no part. So the sweep reads the end of the units that run, and is complete."""
    actions[FIRST, "watch"] = _pause

    result = cli("roadmap", "sweep", "--skip-if-paused", env={"ROADMAP_SWEEP_EVENT": event})

    assert result.exit_code == 0, result.output
    assert started == [(repo, row) for repo in (FIRST, SECOND) for row in ROWS]
    assert creates == []
    assert len(otlp.points(ROADMAP_SWEEP_LAST_SUCCESS_TIMESTAMP.name)) == 2


def test_a_sweep_that_starts_in_the_pause_runs_its_rows_and_names_the_end_and_the_event(
    cli: Cli, creates: list[str], started: list[tuple[str, str]]
) -> None:
    until = _pause()

    result = cli(
        "roadmap", "sweep", "--skip-if-paused", env={"ROADMAP_SWEEP_EVENT": "issues.labeled"}
    )

    assert (result.exit_code, creates) == (0, [])
    assert started == [(repo, row) for repo in (FIRST, SECOND) for row in ROWS]
    assert (until in result.output, "issues.labeled" in result.output) == (True, True)


def test_a_manual_sweep_creates_its_units_during_the_pause(cli: Cli, creates: list[str]) -> None:
    until = _pause()

    result = cli("roadmap", "sweep")

    assert result.exit_code == 0, result.output
    assert len(creates) == 2
    assert until not in result.output


# ── The lost sweep lock ───────────────────────────────────────────────────────


def test_a_lock_that_is_gone_between_two_rows_ends_the_work_on_the_repository(
    cli: Cli,
    store: FakeValkey,
    actions: RowActions,
    started: list[tuple[str, str]],
    otlp: FakeCollector,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The key of the lock goes away while the row `watch` runs, so another sweep can start on the
    same clone. No later row of that repository starts, its sweep is not complete, and the second
    repository still gets its work."""
    actions[FIRST, "watch"] = lambda: store.delete(sweep.sweep_lock_key(FIRST))

    result = cli("roadmap", "sweep")

    assert result.exit_code == 1, result.output
    assert started == [(FIRST, "watch"), *((SECOND, row) for row in ROWS)]
    (line,) = [line for line in _errors(caplog) if sweep.sweep_lock_key(FIRST) in line]
    assert "implement" in line
    points = otlp.points(ROADMAP_SWEEP_LAST_SUCCESS_TIMESTAMP.name)
    assert [attributes["repo"] for attributes, _value in points] == [SECOND]


def test_a_lock_that_another_sweep_took_ends_the_work_on_the_repository(
    cli: Cli, store: FakeValkey, actions: RowActions, started: list[tuple[str, str]]
) -> None:
    key = sweep.sweep_lock_key(FIRST)
    actions[FIRST, "watch"] = lambda: store.set(key, "another-sweep")

    result = cli("roadmap", "sweep", "--repo", FIRST)

    assert (result.exit_code, started) == (1, [(FIRST, "watch")])
    assert store.get(key) == "another-sweep"


# ── A short outage of GitHub ──────────────────────────────────────────────────


@pytest.fixture
def outage(github: GitHubApiFake) -> None:
    """GitHub answers each request for the first repository with 503, also after the retries."""
    answer = github_json({"message": "No server is currently available"}, status=503)
    github.route("GET", f"/repos/{FIRST}", answer)


@pytest.mark.usefixtures("outage")
def test_a_sweep_that_only_an_outage_failed_ends_with_the_status_that_argo_retries(
    cli: Cli, store: FakeValkey, started: list[tuple[str, str]]
) -> None:
    """Each row still starts, the halt stays unset, and the status is 75 (#12219)."""
    result = cli("roadmap", "sweep")

    assert (result.exit_code, store.get(HALT_KEY)) == (75, None), result.output
    assert started == [(repo, row) for repo in (FIRST, SECOND) for row in ROWS]


@pytest.mark.usefixtures("outage")
def test_a_sweep_with_one_other_failure_ends_with_status_1(cli: Cli, actions: RowActions) -> None:
    """A retry does not repair a defect, so the outage in another row does not hide it."""

    def fail() -> None:
        raise ValueError("a defect")

    actions[SECOND, "stage"] = fail

    assert cli("roadmap", "sweep").exit_code == 1


@pytest.mark.usefixtures("outage")
def test_a_metrics_run_that_an_outage_failed_keeps_status_1(cli: Cli) -> None:
    assert cli("roadmap", "metrics").exit_code == 1
