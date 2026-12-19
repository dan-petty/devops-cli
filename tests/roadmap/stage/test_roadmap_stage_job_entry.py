"""The stage Job: `devops roadmap stage --job-item <n>` plans one item in a pod of its own (#5483).

The selection is the normal one, narrowed to the item. The phases hold a request budget and a time
budget, and end with the exit code of the Kubernetes Job: 0 for a result, 1 for a failure, 75 for
an eviction, which the pod failure policy runs again, and 143 for the deadline. At its end the Job
checks in: it writes its result and clears the check-out of the Service, only when the check-out
names this Job. Then it writes the result line of its attempt to stderr, only when its check-in
found its check-out (#5556). The ends of `prepare` are in `test_roadmap_stage_prepare_ends.py`.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
from pydantic import ValidationError

from devops_cli.ai.client.models import AICredentialsError
from devops_cli.config.constants import (
    CONST_GITHUB_APP_PRIVATE_KEY_ENV,
    CONST_ROADMAP_RUN_MODEL_CLONE_DIRNAME,
)
from devops_cli.config.settings import RoadmapConfig
from devops_cli.core import clock as clock_seam
from devops_cli.exceptions import GitHubOperationError, RoadmapStageError
from devops_cli.github.rate_limiter import get_github_rate_limiter
from devops_cli.roadmap.body_hash import body_hashes
from devops_cli.roadmap.job_result import LINE_PREFIX
from devops_cli.roadmap.planned import PlannedChanges
from devops_cli.roadmap.stage import stage_job
from devops_cli.roadmap.stage.stage import parse_filters, select_stageable
from devops_cli.roadmap.stage.stage_job import job_time_budget
from devops_cli.roadmap.stage.stage_left_out import LeftOutKind
from devops_cli.roadmap.stage.stage_rejected import RejectedPlan
from devops_cli.roadmap.stores.store import StageRecordKey
from tests.support.fakes.github import github_json
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.github_identity import fail_the_github_lookup
from tests.support.model_script import ModelScript, say
from tests.support.roadmap_stage import (
    STAGE_REPO,
    VALID_REPORT,
    StageRepo,
    seed_stageable,
    validate_args,
)
from tests.support.roadmap_stage_phases import plan_files

if TYPE_CHECKING:
    from tests.support.fakes.github import GitHubApiFake
    from tests.support.fakes.model import ModelFake
    from tests.support.fakes.openspec import OpenSpecFake

pytestmark = [pytest.mark.usefixtures("keyring_store"), pytest.mark.live("git")]

Cli = Callable[..., Any]

NOW = datetime(2026, 11, 13, 12, 0, tzinfo=UTC)
JOB = "devops-cli-stage-roadmap-1-0123456789"
OTHER_JOB = "devops-cli-stage-roadmap-1-9876543210"
BRANCH = "fix/1-the-job-drops-a-comment"
PULLS = f"/repos/{STAGE_REPO}/pulls"
OPENED = github_json({"number": 5, "html_url": "https://example.com/pull/5"}, status=201)
NO_PLANS = PlannedChanges("main", {}, {})
BUDGET = 9000
RESULT_LOGGER = "devops_cli.roadmap.job_result"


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


@pytest.fixture
def store() -> InMemoryRoadmapStore:
    return InMemoryRoadmapStore(repo=STAGE_REPO)


@pytest.fixture(autouse=True)
def valid_openspec(openspec_fake: OpenSpecFake) -> OpenSpecFake:
    openspec_fake.script_sequence(validate_args("1-the-job-drops-a-comment"), (0, VALID_REPORT))
    return openspec_fake


@pytest.fixture
def stageable(
    store: InMemoryRoadmapStore, github_api: GitHubApiFake, config: Callable[..., Path]
) -> int:
    """One Ready bug that the Service checked out for the Job `JOB`, which this pod runs."""
    config(roadmap={"stage": {"job": JOB}})
    number = seed_stageable(store)
    _check_out(store, number, JOB)
    github_api.route("POST", PULLS, OPENED)
    github_api.route(
        "POST",
        f"{PULLS}/5/requested_reviewers",
        github_json({"requested_reviewers": []}),
    )
    return number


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


def _record(store: InMemoryRoadmapStore, number: int = 1) -> dict[str, str]:
    item = store.item(number)
    assert item is not None
    return {str(key): value for key, value in item.job_record.items() if value is not None}


def _check_out_marks(store: InMemoryRoadmapStore, number: int = 1) -> list[str]:
    record = _record(store, number)
    return [key for key in ("stage.job", "stage.job_at", "stage.job_deadline") if key in record]


def _pushed(repo: StageRepo) -> list[str]:
    return repo.origin_git("branch", "--format=%(refname:short)").split()


# ── The selection of `--job-item` ─────────────────────────────────────────────


def _selected(store: InMemoryRoadmapStore, number: int) -> tuple[list[int], dict]:
    selection = select_stageable(
        store,
        filters=parse_filters(()),
        holder_of=lambda _issue, _branch: None,
        planned=NO_PLANS,
        item_number=number,
        limit=5,
        planned_limit=20,
        now=NOW,
    )
    return (
        [target.item.number for target in selection.selected],
        {left.number: left.kind for left in selection.left_out},
    )


def _mark(store: InMemoryRoadmapStore, number: int, marks: dict[StageRecordKey, str]) -> None:
    item = store.item(number)
    assert item is not None
    store.set_marks(item, marks)


def _rejected(store: InMemoryRoadmapStore, number: int) -> dict[StageRecordKey, str]:
    item = store.item(number)
    assert item is not None
    rejected = RejectedPlan(
        pull=9, text_hash=body_hashes(item.body)[0], closed_at=NOW - timedelta(days=1)
    )
    return {StageRecordKey.REJECTED: rejected.record}


def _failed_lately(_store: InMemoryRoadmapStore, _number: int) -> dict[StageRecordKey, str]:
    return {
        StageRecordKey.FAILED_AT: (NOW - timedelta(minutes=5)).isoformat(),
        StageRecordKey.FAILED_ERROR: "AIClientError",
    }


def _split(_store: InMemoryRoadmapStore, _number: int) -> dict[StageRecordKey, str]:
    from devops_cli.config.constants import CONST_ROADMAP_IMPLEMENT_FILE_MAX_TOKENS

    return {
        StageRecordKey.NEEDS_SPLIT: "group 1 holds 90000 tokens",
        StageRecordKey.FILE_CAP: str(CONST_ROADMAP_IMPLEMENT_FILE_MAX_TOKENS),
    }


@pytest.mark.parametrize(
    ("marks", "kind"),
    [
        pytest.param(_rejected, LeftOutKind.REJECTED, id="rejected-plan"),
        pytest.param(_failed_lately, LeftOutKind.FAILED_LATELY, id="failure-wait"),
        pytest.param(_split, LeftOutKind.RECORDED_SPLIT, id="recorded-split"),
    ],
)
def test_the_job_item_keeps_every_rule_of_the_normal_selection(
    store: InMemoryRoadmapStore,
    marks: Callable[[InMemoryRoadmapStore, int], dict[StageRecordKey, str]],
    kind: LeftOutKind,
) -> None:
    number = seed_stageable(store)
    _mark(store, number, marks(store, number))

    assert _selected(store, number) == ([], {number: kind})


def test_the_job_item_takes_a_ready_item_with_no_mark(store: InMemoryRoadmapStore) -> None:
    number = seed_stageable(store)

    assert _selected(store, number) == ([number], {})


# ── The entry point ───────────────────────────────────────────────────────────


def test_a_refused_key_keeps_exit_1(
    cli: Cli,
    roadmap_store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    model_fake: ModelFake,
    config: Callable[..., Path],
) -> None:
    config(roadmap={"stage": {"job": JOB}})
    number = seed_stageable(roadmap_store)
    _check_out(roadmap_store, number, JOB)
    model_fake.answer(AICredentialsError("refused key", status=401))

    result = _stage(cli, stage_repo, "--job-item", str(number), "--confirm")

    record = _record(roadmap_store, number)
    assert (
        result.exit_code,
        "stage.job_result" in record,
        record.get("stage.job"),
        _check_out_marks(roadmap_store, number),
    ) == (
        1,
        False,
        JOB,
        ["stage.job", "stage.job_at", "stage.job_deadline"],
    )


# ── The result line of the Job ────────────────────────────────────────────────


class CheckInAtLine(logging.Handler):
    """The result of each result line, and whether the record of the item held the check-in of
    the Job when the line was logged."""

    def __init__(self, store: InMemoryRoadmapStore, number: int) -> None:
        super().__init__(logging.INFO)
        self.store, self.number = store, number
        self.lines: list[tuple[str, bool]] = []

    def emit(self, record: logging.LogRecord) -> None:
        message = record.getMessage()
        if not message.startswith(LINE_PREFIX):
            return
        fields = dict(field.split("=", 1) for field in message.removeprefix(LINE_PREFIX).split())
        item = self.store.item(self.number)
        self.lines.append(
            (
                fields["result"],
                item is not None and bool(item.job_record.get(StageRecordKey.JOB_RESULT)),
            )
        )


@pytest.fixture
def check_in_at_line(store: InMemoryRoadmapStore, stageable: int) -> Iterator[CheckInAtLine]:
    handler = CheckInAtLine(store, stageable)
    logger = logging.getLogger(RESULT_LOGGER)
    level = logger.level
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    try:
        yield handler
    finally:
        logger.removeHandler(handler)
        logger.setLevel(level)


def test_a_token_for_the_repository_of_the_job_passes_in_any_case(
    config: Callable[..., Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(CONST_GITHUB_APP_PRIVATE_KEY_ENV, "app-key")
    config(service={"github_app": {"token_repository": STAGE_REPO.upper()}})

    assert stage_job.require_job_token_scope(STAGE_REPO) is None


def test_a_person_without_the_app_key_runs_with_their_own_token(
    config: Callable[..., Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv(CONST_GITHUB_APP_PRIVATE_KEY_ENV, raising=False)
    config(service={"github_app": {"token_repository": None}})

    assert stage_job.require_job_token_scope(STAGE_REPO) is None


@pytest.mark.parametrize(
    ("deadline", "expected"),
    [
        pytest.param(None, BUDGET, id="no-deadline"),
        pytest.param(timedelta(seconds=10800), BUDGET, id="full-deadline"),
        pytest.param(timedelta(seconds=3000), 1200, id="retried-pod"),
        pytest.param(timedelta(seconds=1000), 0, id="no-time-left"),
    ],
)
def test_the_time_budget_is_the_setting_cut_to_the_deadline_less_the_margin(
    deadline: timedelta | None, expected: int
) -> None:
    """tool < step < Job deadline: the budget ends 1800 s before the deadline of the Job, which
    counts across the pods of the Job, so a pod that runs again gets the time that is left."""
    assert job_time_budget(BUDGET, None if deadline is None else NOW + deadline, NOW) == expected


@pytest.mark.parametrize(
    "roadmap",
    [
        pytest.param({"stage": {"time_budget_seconds": 9001}}, id="budget-past-the-deadline"),
        pytest.param(
            {"stage": {"time_budget_seconds": 30}, "mcp": {"timeout_seconds": 30}},
            id="budget-not-past-a-tool-call",
        ),
    ],
)
def test_the_settings_refuse_a_budget_that_breaks_the_nested_timeouts(
    roadmap: dict[str, Any],
) -> None:
    with pytest.raises(ValidationError, match="time_budget_seconds"):
        RoadmapConfig.model_validate(roadmap)


def test_the_settings_of_the_stage_job_have_their_defaults() -> None:
    stage = RoadmapConfig().stage

    assert (
        stage.time_budget_seconds,
        stage.job,
        stage.job_deadline,
    ) == (BUDGET, None, None)


# ── The command ───────────────────────────────────────────────────────────────


def _stage(cli: Cli, repo: StageRepo, *args: str) -> Any:
    return cli("roadmap", "stage", "--repo", STAGE_REPO, "--source", str(repo.clone), *args)


# ── The structure of the entry point ──────────────────────────────────────────


# ── The phases of the stage Job (#6705) ───────────────────────────────────────


@pytest.mark.parametrize(
    ("args", "named"),
    [
        pytest.param(("--job-item", "1", "--confirm", "--phase", "agent"), "--work", id="no-work"),
        pytest.param(
            ("--job-item", "1", "--phase", "prepare", "--work", "run"), "--work", id="no-confirm"
        ),
        pytest.param(
            ("--confirm", "--phase", "publish", "--work", "run"), "--work", id="no-job-item"
        ),
        pytest.param(
            (
                "--job-item",
                "1",
                "--confirm",
                "--phase",
                "publish",
                "--work",
                "run",
                "--source",
                ".",
            ),
            "--source",
            id="source-for-publish",
        ),
        pytest.param(
            ("--job-item", "1", "--confirm", "--phase", "agent", "--work", "run", "--source", "."),
            "--source",
            id="source-for-agent",
        ),
    ],
)
def test_a_phase_needs_its_job_item_confirm_and_a_run_folder_and_no_source_after_prepare(
    cli: Cli, model_fake: ModelFake, tmp_path: Path, args: tuple[str, ...], named: str
) -> None:
    result = cli("roadmap", "stage", "--repo", STAGE_REPO, *args)

    assert (result.exit_code, model_fake.call_count) == (1, 0)
    assert named in result.output
    assert not (tmp_path / "run").exists()


def test_the_three_phases_run_in_turn_on_one_run_folder(
    cli: Cli,
    roadmap_store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    github_api: GitHubApiFake,
    openspec_fake: OpenSpecFake,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Each phase makes its process unreadable to its children first. The spy replaces the kernel
    call, which would change the test run. A stub agent writes the plan files, as the shell
    of the agent would, and ends."""
    from devops_cli.ai.client import factory
    from devops_cli.core import process_hardening
    from devops_cli.core.process import get_process_runner, set_process_runner
    from tests.support.fakes.process import ProcessFake
    from tests.support.roadmap_stage_phases import PreCommit

    get_github_rate_limiter().update_quota(
        "graphql", remaining=5000, limit=5000, reset_epoch=time.time() + 600.0
    )
    openspec_fake.script_sequence(validate_args("1-the-job-drops-a-comment"), (0, VALID_REPORT))
    github_api.route("POST", PULLS, OPENED)
    github_api.route(
        "POST",
        f"{PULLS}/5/requested_reviewers",
        github_json({"requested_reviewers": []}),
    )
    number = seed_stageable(roadmap_store)
    work = tmp_path / "run"
    clone = work / "work" / CONST_ROADMAP_RUN_MODEL_CLONE_DIRNAME
    now = datetime.now(UTC)

    def stub_agent() -> None:
        for path, text in plan_files(now.date()).items():
            (clone / path).parent.mkdir(parents=True, exist_ok=True)
            (clone / path).write_text(text, encoding="utf-8")

    calls: list[str] = []
    monkeypatch.setattr(process_hardening, "deny_environment_reads", lambda: calls.append("hard"))
    monkeypatch.setattr(
        factory,
        "get_task_model",
        lambda _task: ModelScript(say("done"), effects={1: stub_agent}).model(),
    )
    base = ("--job-item", str(number), "--confirm", "--work", str(work))

    codes = [_stage(cli, stage_repo, *base, "--phase", "prepare").exit_code]
    previous_runner = get_process_runner()
    agent_fake = ProcessFake()
    PreCommit(agent_fake)
    set_process_runner(agent_fake)
    try:
        with pytest.MonkeyPatch.context() as patch:
            fail_the_github_lookup(patch)
            codes.append(
                cli("roadmap", "stage", "--repo", STAGE_REPO, *base, "--phase", "agent").exit_code
            )
    finally:
        set_process_runner(previous_runner)
    codes.append(
        cli("roadmap", "stage", "--repo", STAGE_REPO, *base, "--phase", "publish").exit_code
    )

    item = roadmap_store.item(number)
    assert item is not None
    assert (codes, calls, item.job_record.get(StageRecordKey.PR)) == ([0, 0, 0], ["hard"] * 3, "5")


@pytest.mark.parametrize(
    ("error", "code"),
    [
        pytest.param(GitHubOperationError("HTTP 502", operation="roadmap.read"), 75, id="retried"),
        pytest.param(RoadmapStageError("The plan is refused."), 1, id="refused"),
    ],
)
def test_prepare_exits_0_on_an_end_that_fails_and_publish_exits_with_its_code(
    cli: Cli,
    roadmap_store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    github_api: GitHubApiFake,
    config: Callable[..., Path],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    error: Exception,
    code: int,
) -> None:
    """Argo reads only the exit code of the main container, which runs `publish`, and it retries
    only 75. So `prepare` records its end in the state file and exits 0, and `publish` does no
    work and exits with the recorded code (#6594)."""
    from devops_cli.core import process_hardening

    # The kernel call would leave this worker process unreadable for the tests that follow.
    monkeypatch.setattr(process_hardening, "deny_environment_reads", lambda: None)
    get_github_rate_limiter().update_quota(
        "graphql", remaining=5000, limit=5000, reset_epoch=time.time() + 600.0
    )
    config(roadmap={"stage": {"job": JOB}})
    number = seed_stageable(roadmap_store)
    _check_out(roadmap_store, number, JOB)

    def stop(_number: int) -> Any:
        raise error

    monkeypatch.setattr(roadmap_store, "comments_on", stop)
    base = ("--job-item", str(number), "--confirm", "--work", str(tmp_path / "run"))

    prepared = _stage(cli, stage_repo, *base, "--phase", "prepare")
    published = cli("roadmap", "stage", "--repo", STAGE_REPO, *base, "--phase", "publish")
    codes = [prepared.exit_code, published.exit_code]

    opened = [r for r in github_api.sent if r.method == "POST" and r.url.path.endswith("/pulls")]
    assert (codes, _pushed(stage_repo), opened) == ([0, code], ["main"], [])


def test_stage_job_result_line_carries_effort_after_first_pass(
    cli: Cli,
    roadmap_store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
    config: Callable[..., Path],
    tmp_path: Path,
) -> None:
    """A stage job attempt writes `effort=<low|none>` right after `first_pass=` (#6008)."""
    from devops_cli.core import process_hardening
    from devops_cli.roadmap.stores.store import ItemField

    monkeypatch.setattr(process_hardening, "deny_environment_reads", lambda: None)
    config(
        roadmap={
            "stage": {
                "job": JOB,
                "job_deadline": (datetime.now(UTC) - timedelta(minutes=5)).isoformat(),
            }
        }
    )
    low_item = seed_stageable(roadmap_store)
    low_held = roadmap_store.item(low_item)
    assert low_held is not None
    roadmap_store.set_field(low_held, ItemField.EFFORT, "Low")
    _check_out(roadmap_store, low_item, JOB)

    none_item = seed_stageable(roadmap_store, "fix(roadmap): the job drops another comment")
    _check_out(roadmap_store, none_item, JOB)

    with caplog.at_level(logging.INFO, logger=RESULT_LOGGER):
        first = _stage(
            cli,
            stage_repo,
            "--job-item",
            str(low_item),
            "--confirm",
            "--phase",
            "prepare",
            "--work",
            str(tmp_path / "run-low"),
        )
        second = _stage(
            cli,
            stage_repo,
            "--job-item",
            str(none_item),
            "--confirm",
            "--phase",
            "prepare",
            "--work",
            str(tmp_path / "run-none"),
        )

    assert (first.exit_code, second.exit_code) == (0, 0)
    stage_lines = [
        record.getMessage()
        for record in caplog.records
        if record.getMessage().startswith(f"{LINE_PREFIX} job=stage ")
    ]
    assert len(stage_lines) == 2
    assert f" item=#{low_item} " in stage_lines[0]
    assert " first_pass=false effort=low " in stage_lines[0]
    assert f" item=#{none_item} " in stage_lines[1]
    assert " first_pass=false effort=none " in stage_lines[1]


def test_stage_job_result_line_defaults_to_coder_and_logs_kilo_at_end(
    cli: Cli,
    roadmap_store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
    config: Callable[..., Path],
    tmp_path: Path,
) -> None:
    """Default `roadmap.stage.engine` logs `engine=coder` and `kilo` logs `engine=kilo` after `version=` (#7269)."""
    from devops_cli import __version__
    from devops_cli.core import process_hardening

    monkeypatch.setattr(process_hardening, "deny_environment_reads", lambda: None)
    config(
        roadmap={
            "stage": {
                "job": JOB,
                "job_deadline": (datetime.now(UTC) - timedelta(minutes=5)).isoformat(),
            }
        }
    )
    first_item = seed_stageable(roadmap_store)
    _check_out(roadmap_store, first_item, JOB)
    second_item = seed_stageable(roadmap_store, "fix(roadmap): the job runs kilo engine")
    _check_out(roadmap_store, second_item, JOB)

    with caplog.at_level(logging.INFO, logger=RESULT_LOGGER):
        first = _stage(
            cli,
            stage_repo,
            "--job-item",
            str(first_item),
            "--confirm",
            "--phase",
            "prepare",
            "--work",
            str(tmp_path / "run-coder"),
        )
        monkeypatch.setenv("DEVOPS_CLI_ROADMAP_STAGE_ENGINE", "kilo")
        second = _stage(
            cli,
            stage_repo,
            "--job-item",
            str(second_item),
            "--confirm",
            "--phase",
            "prepare",
            "--work",
            str(tmp_path / "run-kilo"),
        )

    assert (first.exit_code, second.exit_code) == (0, 0)
    stage_lines = [
        record.getMessage()
        for record in caplog.records
        if record.getMessage().startswith(f"{LINE_PREFIX} job=stage ")
    ]
    assert len(stage_lines) == 2
    assert stage_lines[0].endswith(f"version={__version__} engine=coder")
    assert stage_lines[1].endswith(f"version={__version__} engine=kilo")
