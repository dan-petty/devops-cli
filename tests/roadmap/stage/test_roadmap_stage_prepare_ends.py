"""How `prepare` of the stage Job ends when it cannot hand the run to the agent (#6705, #8039).

`prepare_stage_job` ends the run with its own check-in when the time ran out, when SIGTERM came,
when an error stopped it, or when a decision (a false premise) settled the item. The tests drive
the real `prepare_stage_job` over a real clone and the in-memory store, and fail the store read of
the comments of the item to stop the run after its time budget started. They check the exit code,
the check-in, the check-out, the state file and the result line of the attempt. The result line
belongs to the actor that writes the check-in of the attempt, so it waits for that check-in (#5556).
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

from devops_cli.ai.client.models import AICredentialsError
from devops_cli.config.constants import (
    CONST_GITHUB_APP_PRIVATE_KEY_ENV,
    CONST_ROADMAP_OWNER_SERVICE,
    CONST_ROADMAP_PHASE_INPUT_FILE,
    CONST_ROADMAP_PHASE_STATE_FILE,
    CONST_ROADMAP_STAGE_COMMENT_MARKER,
)
from devops_cli.core import clock as clock_seam
from devops_cli.exceptions import (
    GitHubOperationError,
    GitOperationError,
    RoadmapStageError,
    RoadmapTimeBudgetError,
)
from devops_cli.github.rate_limiter import get_github_rate_limiter
from devops_cli.roadmap import run as run_module
from devops_cli.roadmap.attempt_kill import AttemptKill, AttemptKilled
from devops_cli.roadmap.phases.files import RunFolders
from devops_cli.roadmap.stage import stage_job, stage_job_phases
from devops_cli.roadmap.stage.stage_job import JobCheckIn, StageJobExit
from devops_cli.roadmap.stage.stage_job_phases import StageState, prepare_stage_job
from devops_cli.roadmap.stores.store import ItemField, StageRecordKey
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.roadmap_job_result import result_fields
from tests.support.roadmap_stage import STAGE_REPO, StageRepo, seed_stageable

if TYPE_CHECKING:
    from tests.support.fakes.github import GitHubApiFake

pytestmark = pytest.mark.usefixtures("keyring_store")

NOW = datetime(2026, 11, 13, 12, 0, tzinfo=UTC)
JOB = "devops-cli-stage-roadmap-1-0123456789"
OTHER_JOB = "devops-cli-stage-roadmap-1-9876543210"
BUDGET = 9000
RESULT_LOGGER = "devops_cli.roadmap.job_result"
CHECK_OUT = ["stage.job", "stage.job_at", "stage.job_deadline"]


@pytest.fixture(autouse=True)
def _fake_github(github_api: GitHubApiFake) -> None:
    """The GraphQL quota that the snapshot reads of `prepare` need."""
    get_github_rate_limiter().update_quota(
        "graphql", remaining=5000, limit=5000, reset_epoch=time.time() + 600.0
    )


class StepClock:
    """The monotonic reading of the clock seam, moved only by the test."""

    def __init__(self) -> None:
        self._now = 0.0

    def monotonic(self) -> float:
        return self._now

    def shift(self, seconds: float) -> None:
        self._now += seconds


@pytest.fixture
def step_clock(monkeypatch: pytest.MonkeyPatch) -> StepClock:
    fake = StepClock()
    monkeypatch.setattr(clock_seam, "monotonic", fake.monotonic)
    return fake


class StoppedStore(InMemoryRoadmapStore):
    """A store whose read of the comments runs `before`, then raises `error`. `prepare` reads the
    comments after its time budget started and before it hands the run to the agent, so the error
    stops the run at the place where a kill or an outage stops it."""

    def __init__(self, error: BaseException, before: Callable[[], None] | None = None) -> None:
        super().__init__(repo=STAGE_REPO)
        self.error = error
        self.before = before

    def comments_on(self, number: int) -> Any:
        if self.before is not None:
            self.before()
        raise self.error


@pytest.fixture
def folders(tmp_path: Path) -> RunFolders:
    return RunFolders(tmp_path / "run").make()


def _check_out(store: InMemoryRoadmapStore, number: int, job: str) -> None:
    item = store.item(number)
    assert item is not None
    store.set_marks(
        item,
        {
            StageRecordKey.JOB: job,
            StageRecordKey.JOB_AT: NOW.isoformat(),
            StageRecordKey.JOB_DEADLINE: (NOW + timedelta(hours=3)).isoformat(),
        },
    )


def _record(store: InMemoryRoadmapStore, number: int) -> dict[str, str]:
    item = store.item(number)
    assert item is not None
    return {str(key): value for key, value in item.job_record.items() if value is not None}


def _marks(store: InMemoryRoadmapStore, number: int) -> list[str]:
    record = _record(store, number)
    return [key for key in CHECK_OUT if key in record]


def _prepare(
    store: InMemoryRoadmapStore, repo: StageRepo | None, folders: RunFolders, number: int
) -> Any:
    source = None if repo is None else repo.clone
    return prepare_stage_job(store, folders, repo=STAGE_REPO, item=number, source=source, now=NOW)


def _state(folders: RunFolders) -> StageState:
    return StageState.model_validate_json(
        (folders.state / CONST_ROADMAP_PHASE_STATE_FILE).read_text(encoding="utf-8")
    )


def _line(caplog: pytest.LogCaptureFixture) -> list[tuple[str, str, str, str]]:
    """The result, success, class and infra fields of each result line, in order."""
    return [
        (fields["result"], fields["success"], fields["class"], fields["infra"])
        for fields in result_fields(caplog)
    ]


@pytest.fixture
def job_config(config: Callable[..., Path]) -> Callable[..., Path]:
    """Name the Job `JOB` and give it the time budget `BUDGET`."""

    def apply(**stage: Any) -> Path:
        return config(roadmap={"stage": {"job": JOB, "time_budget_seconds": BUDGET, **stage}})

    return apply


@pytest.fixture
def checked_out(job_config: Callable[..., Path]) -> Callable[[InMemoryRoadmapStore], int]:
    """Seed one Ready item that the Service checked out for the Job `JOB`."""
    job_config()

    def seed(store: InMemoryRoadmapStore) -> int:
        number = seed_stageable(store)
        _check_out(store, number, JOB)
        return number

    return seed


# ── The time ran out, or SIGTERM came ─────────────────────────────────────────


@pytest.mark.parametrize("service_job", [True, False], ids=["service-job", "person-job"])
def test_a_job_with_no_time_left_before_its_deadline_ends_143_with_one_result_line(
    stage_repo: StageRepo,
    folders: RunFolders,
    job_config: Callable[..., Path],
    caplog: pytest.LogCaptureFixture,
    *,
    service_job: bool,
) -> None:
    """The check-in of a Job that the Service checked out logs the line of its `deadline` end. A
    Job that a person starts has no check-in, and logs the same line itself (#5556)."""
    job_config(job_deadline=(NOW + timedelta(seconds=600)).isoformat())
    store = InMemoryRoadmapStore(repo=STAGE_REPO)
    number = seed_stageable(store)
    if service_job:
        _check_out(store, number, JOB)

    with caplog.at_level(logging.INFO, logger=RESULT_LOGGER):
        run = _prepare(store, stage_repo, folders, number)

    item = store.item(number)
    assert item is not None
    raw_check_in = item.job_record.get(StageRecordKey.JOB_RESULT)
    assert (run.exit_code, run.result, bool(raw_check_in)) == (
        StageJobExit.DEADLINE,
        "deadline",
        service_job,
    )
    if service_job:
        assert raw_check_in is not None
        assert JobCheckIn.model_validate_json(raw_check_in).result == "deadline"
    assert _line(caplog) == [("failed", "false", "timeout", "false")]
    assert [fields["unit"] for fields in result_fields(caplog)] == [JOB]
    state = _state(folders)
    assert (state.ended, state.end) == (True, StageJobExit.DEADLINE)
    assert not (folders.work / CONST_ROADMAP_PHASE_INPUT_FILE).exists()


@pytest.mark.usefixtures("step_clock")
def test_sigterm_before_the_budget_ends_exits_75_and_keeps_the_check_out(
    folders: RunFolders, checked_out: Callable[[InMemoryRoadmapStore], int], stage_repo: StageRepo
) -> None:
    """An eviction or a drain: the Job controller runs the pod again, and the check-out stays."""
    store = StoppedStore(AttemptKilled())
    number = checked_out(store)

    run = _prepare(store, stage_repo, folders, number)

    record = _record(store, number)
    assert (run.exit_code, run.kill, _marks(store, number)) == (
        StageJobExit.EVICTED,
        AttemptKill.EVICTED,
        CHECK_OUT,
    )
    assert ("stage.job_result" in record, "stage.failed_at" in record) == (False, False)
    state = _state(folders)
    assert (state.ended, state.end) == (True, StageJobExit.EVICTED)


def test_sigterm_after_the_budget_exits_143_records_the_deadline_and_checks_in(
    folders: RunFolders,
    checked_out: Callable[[InMemoryRoadmapStore], int],
    stage_repo: StageRepo,
    step_clock: StepClock,
) -> None:
    store = StoppedStore(AttemptKilled(), before=lambda: step_clock.shift(BUDGET + 1))
    number = checked_out(store)

    run = _prepare(store, stage_repo, folders, number)

    item = store.item(number)
    assert item is not None
    check_in = JobCheckIn.model_validate_json(item.job_record[StageRecordKey.JOB_RESULT])
    record = _record(store, number)
    assert (
        run.exit_code,
        run.kill,
        check_in.result,
        _marks(store, number),
        record["stage.failed_class"],
        record["stage.failed_at"],
        record["stage.plan_defects"],
    ) == (
        StageJobExit.DEADLINE,
        AttemptKill.DEADLINE,
        "deadline",
        [],
        "timeout",
        NOW.isoformat(),
        "1",
    )
    assert _state(folders).end is StageJobExit.DEADLINE


def test_a_spent_time_budget_ends_143_with_the_class_timeout_and_no_kill(
    folders: RunFolders, checked_out: Callable[[InMemoryRoadmapStore], int], stage_repo: StageRepo
) -> None:
    store = StoppedStore(RoadmapTimeBudgetError("roadmap.stage.time_budget_seconds is spent"))
    number = checked_out(store)

    run = _prepare(store, stage_repo, folders, number)

    item = store.item(number)
    assert item is not None
    check_in = JobCheckIn.model_validate_json(item.job_record[StageRecordKey.JOB_RESULT])
    assert (run.exit_code, run.kill, check_in.result, _marks(store, number)) == (
        StageJobExit.DEADLINE,
        None,
        "deadline",
        [],
    )
    assert _record(store, number)["stage.failed_class"] == "timeout"


# ── An error stopped the run ──────────────────────────────────────────────────


def test_refused_credentials_raise_and_leave_the_check_out_and_write_no_state(
    folders: RunFolders, checked_out: Callable[[InMemoryRoadmapStore], int], stage_repo: StageRepo
) -> None:
    """A spent or refused provider key is no result of the item: the Job fails, the check-out
    stays, and the recovery of the Service checks in for the end."""
    store = StoppedStore(AICredentialsError("The provider refused the key."))
    number = checked_out(store)

    with pytest.raises(AICredentialsError, match="refused the key"):
        _prepare(store, stage_repo, folders, number)

    record = _record(store, number)
    assert (_marks(store, number), "stage.job_result" in record) == (CHECK_OUT, False)
    assert not (folders.state / CONST_ROADMAP_PHASE_STATE_FILE).exists()


@pytest.mark.parametrize("service_job", [True, False], ids=["service-job", "person-job"])
def test_a_retried_error_exits_75_keeps_the_check_out_and_logs_one_result_line(
    folders: RunFolders,
    job_config: Callable[..., Path],
    stage_repo: StageRepo,
    caplog: pytest.LogCaptureFixture,
    *,
    service_job: bool,
) -> None:
    job_config()
    store = StoppedStore(GitHubOperationError("HTTP 502", operation="roadmap.read"))
    number = seed_stageable(store)
    if service_job:
        _check_out(store, number, JOB)

    with caplog.at_level(logging.INFO, logger=RESULT_LOGGER):
        run = _prepare(store, stage_repo, folders, number)

    assert (run.exit_code, "stage.job_result" in _record(store, number)) == (
        StageJobExit.EVICTED,
        False,
    )
    assert _marks(store, number) == (CHECK_OUT if service_job else [])
    assert _line(caplog) == [("failed", "false", "ci_infra", "true")]


def test_a_retried_error_of_a_job_that_the_service_replaced_logs_no_result_line(
    folders: RunFolders,
    job_config: Callable[..., Path],
    stage_repo: StageRepo,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """While the Job runs, the Service ends its attempt, writes the line of a failed end, and
    checks the item out for a new Job. The Job writes no second line."""
    job_config()
    store = StoppedStore(GitHubOperationError("HTTP 502", operation="roadmap.read"))
    number = seed_stageable(store)
    _check_out(store, number, JOB)
    store.before = lambda: _check_out(store, number, OTHER_JOB)

    with caplog.at_level(logging.INFO, logger=RESULT_LOGGER):
        run = _prepare(store, stage_repo, folders, number)

    assert run.exit_code is StageJobExit.EVICTED
    assert _line(caplog) == []


def test_an_error_that_no_retry_helps_exits_1_and_checks_in_the_failure(
    folders: RunFolders,
    checked_out: Callable[[InMemoryRoadmapStore], int],
    stage_repo: StageRepo,
    caplog: pytest.LogCaptureFixture,
) -> None:
    store = StoppedStore(RoadmapStageError("The plan is refused."))
    number = checked_out(store)

    with caplog.at_level(logging.INFO, logger=RESULT_LOGGER):
        run = _prepare(store, stage_repo, folders, number)

    item = store.item(number)
    assert item is not None
    check_in = JobCheckIn.model_validate_json(item.job_record[StageRecordKey.JOB_RESULT])
    assert (run.exit_code, check_in.result, _marks(store, number)) == (
        StageJobExit.FAILURE,
        "failed",
        [],
    )
    assert _line(caplog) == [("failed", "false", "plan_defect", "false")]


def test_an_error_of_the_round_that_no_retry_helps_is_raised_after_its_result_line(
    folders: RunFolders,
    checked_out: Callable[[InMemoryRoadmapStore], int],
    stage_repo: StageRepo,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """An error outside the item, such as a refused read of the round, stops `prepare` itself."""
    store = InMemoryRoadmapStore(repo=STAGE_REPO)
    number = checked_out(store)

    def refused(*_args: Any, **_kwargs: Any) -> Any:
        raise RoadmapStageError("The round is refused.")

    monkeypatch.setattr(stage_job_phases, "read_stage_round", refused)

    with (
        caplog.at_level(logging.INFO, logger=RESULT_LOGGER),
        pytest.raises(RoadmapStageError, match="The round is refused"),
    ):
        _prepare(store, stage_repo, folders, number)

    assert _line(caplog) == [("failed", "false", "plan_defect", "false")]
    assert _marks(store, number) == CHECK_OUT


@pytest.mark.parametrize("service_job", [True, False], ids=["service-job", "person-job"])
def test_a_retried_error_of_the_round_exits_75_and_logs_its_line_only_for_a_known_job(
    folders: RunFolders,
    job_config: Callable[..., Path],
    stage_repo: StageRepo,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    *,
    service_job: bool,
) -> None:
    job_config()
    store = InMemoryRoadmapStore(repo=STAGE_REPO)
    number = seed_stageable(store)
    if service_job:
        _check_out(store, number, JOB)

    def outage(*_args: Any, **_kwargs: Any) -> Any:
        raise GitHubOperationError("HTTP 502", operation="roadmap.read")

    monkeypatch.setattr(stage_job_phases, "read_stage_round", outage)

    with caplog.at_level(logging.INFO, logger=RESULT_LOGGER):
        run = _prepare(store, stage_repo, folders, number)

    assert (run.exit_code, _marks(store, number)) == (
        StageJobExit.EVICTED,
        CHECK_OUT if service_job else [],
    )
    assert _line(caplog) == [("failed", "false", "ci_infra", "true")]
    assert (_state(folders).ended, _state(folders).end) == (True, StageJobExit.EVICTED)


def test_a_clone_failure_exits_75_and_keeps_the_check_out(
    folders: RunFolders,
    job_config: Callable[..., Path],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    job_config()
    held = InMemoryRoadmapStore(repo=STAGE_REPO)
    number = seed_stageable(held)
    _check_out(held, number, JOB)

    def failing_clone(_repo: str) -> Path:
        raise GitOperationError("clone failed")

    monkeypatch.setattr(run_module, "status_clone", lambda repo, **_kwargs: failing_clone(repo))

    with caplog.at_level(logging.INFO, logger=RESULT_LOGGER):
        run = _prepare(held, None, folders, number)

    assert (run.exit_code, "stage.job_result" in _record(held, number), _marks(held, number)) == (
        StageJobExit.EVICTED,
        False,
        CHECK_OUT,
    )
    assert _line(caplog) == [("failed", "false", "ci_infra", "true")]


# ── A pod that acts as the App needs a token for its repository ───────────────


@pytest.mark.parametrize(
    "scoped",
    [pytest.param(None, id="no-token-repository"), pytest.param("example/other", id="other-repo")],
)
def test_a_job_that_acts_as_the_app_without_a_token_for_its_repository_runs_nothing(
    folders: RunFolders,
    checked_out: Callable[[InMemoryRoadmapStore], int],
    config: Callable[..., Path],
    stage_repo: StageRepo,
    monkeypatch: pytest.MonkeyPatch,
    scoped: str | None,
) -> None:
    """A pod that holds the private key of the App plans only with a token for the one repository
    of the item: else the token covers every repository of the installation (#2667)."""
    store = InMemoryRoadmapStore(repo=STAGE_REPO)
    number = checked_out(store)
    written = len(store.writes)
    monkeypatch.setenv(CONST_GITHUB_APP_PRIVATE_KEY_ENV, "app-key")
    config(
        roadmap={"stage": {"job": JOB, "time_budget_seconds": BUDGET}},
        service={"github_app": {"token_repository": scoped}},
    )

    with pytest.raises(RoadmapStageError, match=r"service\.github_app\.token_repository"):
        _prepare(store, stage_repo, folders, number)

    assert (store.writes[written:], _marks(store, number)) == ([], CHECK_OUT)
    assert not (folders.state / CONST_ROADMAP_PHASE_STATE_FILE).exists()


# ── The result line of a run that ends in `prepare` ───────────────────────────


def _refused_item(job: str | None) -> tuple[StoppedStore, int]:
    """A store with one Ready item whose read of the comments fails with a plan defect, so `prepare`
    settles the item as failed with no agent. A `job` is the Job that the Service checked out."""
    store = StoppedStore(RoadmapStageError("The plan is refused."))
    number = seed_stageable(store)
    if job is not None:
        _check_out(store, number, job)
    return store, number


def test_a_failure_of_the_item_checks_in_and_then_logs_one_result_line(
    folders: RunFolders,
    job_config: Callable[..., Path],
    stage_repo: StageRepo,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The actor that writes the check-in of an attempt writes its result line, so the Job and
    the recovery of the Service never both count one attempt (#5556)."""
    job_config()
    store, number = _refused_item(JOB)
    seen: list[tuple[str, bool]] = []

    class AtLine(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            item = store.item(number)
            held = item is not None and bool(item.job_record.get(StageRecordKey.JOB_RESULT))
            seen.append(("result=failed" in record.getMessage(), held))

    handler = AtLine(logging.INFO)
    logging.getLogger(RESULT_LOGGER).addHandler(handler)
    try:
        with caplog.at_level(logging.INFO, logger=RESULT_LOGGER):
            _prepare(store, stage_repo, folders, number)
    finally:
        logging.getLogger(RESULT_LOGGER).removeHandler(handler)

    assert seen == [(True, True)]


def test_a_failure_of_a_job_that_the_check_out_no_longer_names_logs_no_result_line(
    folders: RunFolders,
    job_config: Callable[..., Path],
    stage_repo: StageRepo,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """While the Job runs, the Service ends its attempt and checks the item out for a new Job.
    The Job writes no check-in and no second line."""
    job_config()
    store, number = _refused_item(JOB)
    store.before = lambda: _check_out(store, number, OTHER_JOB)

    with caplog.at_level(logging.INFO, logger=RESULT_LOGGER):
        run = _prepare(store, stage_repo, folders, number)

    assert run.exit_code is StageJobExit.FAILURE
    assert (_line(caplog), _record(store, number)["stage.job"]) == ([], OTHER_JOB)


def test_a_failure_of_a_job_that_a_person_starts_logs_its_result_line(
    folders: RunFolders,
    job_config: Callable[..., Path],
    stage_repo: StageRepo,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """`devops k8s run-job --template stage` names the Job, and no check-out names it. The Service
    does not know the attempt and cannot recover it, so the Job writes its line (#5556)."""
    job_config()
    store, number = _refused_item(None)

    with caplog.at_level(logging.INFO, logger=RESULT_LOGGER):
        run = _prepare(store, stage_repo, folders, number)

    assert run.exit_code is StageJobExit.FAILURE
    assert [fields["item"] for fields in result_fields(caplog)] == [f"#{number}"]


def test_a_failed_check_in_keeps_the_check_out_and_ends_as_a_retried_ci_infra_error(
    folders: RunFolders,
    job_config: Callable[..., Path],
    stage_repo: StageRepo,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The write of the check-in fails inside `prepare`, so `prepare` ends as for any other
    retried error: exit 75, the check-out stays, the pod runs again, and the line of this attempt
    is the one `ci_infra` line (not the line of the failure of the item)."""
    job_config()
    store, number = _refused_item(JOB)
    item = store.item(number)
    assert item is not None
    store.set_field(item, ItemField.OWNER, CONST_ROADMAP_OWNER_SERVICE)
    store.before = lambda: store.fail_write(write="set_field", item=number)

    with caplog.at_level(logging.INFO, logger=RESULT_LOGGER):
        run = _prepare(store, stage_repo, folders, number)

    assert (run.exit_code, "stage.job_result" in _record(store, number)) == (
        StageJobExit.EVICTED,
        False,
    )
    assert (_line(caplog), _marks(store, number)[:1]) == (
        [("failed", "false", "ci_infra", "true")],
        ["stage.job"],
    )


# ── The check-in of an end that fails ─────────────────────────────────────────


def _no_time_left(job_config: Callable[..., Path], **stage: Any) -> None:
    job_config(job_deadline=(NOW + timedelta(seconds=600)).isoformat(), **stage)


def test_a_counted_end_at_the_plan_defect_limit_returns_the_item_to_new_with_a_split_comment(
    folders: RunFolders, job_config: Callable[..., Path], stage_repo: StageRepo
) -> None:
    """A plan that keeps failing is too large for one Job: the end that reaches
    `roadmap.stage.plan_defect_limit` on one body asks refine to split the item."""
    _no_time_left(job_config, plan_defect_limit=1)
    store = InMemoryRoadmapStore(repo=STAGE_REPO)
    number = seed_stageable(store)
    _check_out(store, number, JOB)

    run = _prepare(store, stage_repo, folders, number)

    item = store.item(number)
    assert item is not None
    comments = [comment.body for comment in store.comments_on(number)]
    assert run.exit_code is StageJobExit.DEADLINE
    assert (item.status, _marks(store, number), item.owner) == ("New", [], None)
    assert [CONST_ROADMAP_STAGE_COMMENT_MARKER in body for body in comments] == [True]
    assert "stage.plan_defects" not in _record(store, number)


def test_an_end_of_a_job_whose_draft_exists_is_a_success_with_no_failure_marks(
    folders: RunFolders, job_config: Callable[..., Path], stage_repo: StageRepo
) -> None:
    """The record holds the draft of the Job, so the Job published before its end, and the end is
    `succeeded`."""
    _no_time_left(job_config)
    store = InMemoryRoadmapStore(repo=STAGE_REPO)
    number = seed_stageable(store)
    _check_out(store, number, JOB)
    item = store.item(number)
    assert item is not None
    store.set_marks(item, {StageRecordKey.PR: "5"})

    _prepare(store, stage_repo, folders, number)

    held = store.item(number)
    assert held is not None
    check_in = JobCheckIn.model_validate_json(held.job_record[StageRecordKey.JOB_RESULT])
    assert (check_in.result, "stage.failed_at" in _record(store, number)) == ("succeeded", False)


def test_stage_job_exports_only_live_check_in_surface() -> None:
    """Dead check-in reader is absent from `stage_job` and its `__all__` surface (#8434)."""
    dead = "_".join(("recorded", "check", "in"))
    assert not hasattr(stage_job, dead)
    assert dead not in stage_job.__all__
