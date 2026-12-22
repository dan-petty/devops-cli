"""The checks of `publish` of the stage Job before its one push (#6705).

`publish` reads the outputs of the agent phase as data. It allows only the files of a plan, then
runs the checks in `before_push` of its one `publish_patch`: the secret scan, the date of the
change and `openspec validate --strict`. A missing tool ends as `ci_infra`; each other finding ends
as `plan_defect`. A refused plan pushes no branch.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

from devops_cli.config.constants import (
    CONST_ROADMAP_PHASE_PATCH_MAX_BYTES,
    CONST_ROADMAP_PHASE_STATE_FILE,
    CONST_ROADMAP_STAGE_PLAN_PATCH_FILE,
)
from devops_cli.github.rate_limiter import get_github_rate_limiter
from devops_cli.roadmap.failure import FailureClass
from devops_cli.roadmap.stage.stage_job import StageJobExit, StageJobRun
from devops_cli.roadmap.stage.stage_job_phases import publish_stage_job
from devops_cli.roadmap.stores.store import StageRecordKey
from tests.support.fakes.github import github_json
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.roadmap_stage import (
    STAGE_REPO,
    VALID_REPORT,
    StageRepo,
    validate_args,
    validation_report,
)
from tests.support.roadmap_stage_phases import (
    PHASE_CHANGE,
    PHASE_ROOT,
    hand_over,
    plan_files,
    prepare_run,
)

if TYPE_CHECKING:
    from tests.support.fakes.github import GitHubApiFake
    from tests.support.fakes.openspec import OpenSpecFake

pytestmark = [pytest.mark.usefixtures("keyring_store"), pytest.mark.live("git")]

BRANCH = "fix/1-the-job-drops-a-comment"
SECRET = "ghp_abcdefghijklmnopqrstuvwxyz0123456789"


@pytest.fixture
def store() -> InMemoryRoadmapStore:
    return InMemoryRoadmapStore(repo=STAGE_REPO)


@pytest.fixture
def gate_repo(
    stage_repo: StageRepo, openspec_fake: OpenSpecFake, github_api: GitHubApiFake
) -> StageRepo:
    """A stage repository that the OpenSpec gate reads as sound, and GitHub that opens a draft."""
    get_github_rate_limiter().update_quota(
        "graphql", remaining=5000, limit=5000, reset_epoch=time.time() + 600.0
    )
    openspec_fake.script(validate_args(PHASE_CHANGE), 0, VALID_REPORT)
    github_api.route(
        "POST",
        f"/repos/{STAGE_REPO}/pulls",
        github_json({"number": 5, "html_url": "https://example.com/pull/5"}, status=201),
    )
    github_api.route(
        "POST",
        f"/repos/{STAGE_REPO}/pulls/5/requested_reviewers",
        github_json({"requested_reviewers": []}),
    )
    return stage_repo


def _publish(
    store: InMemoryRoadmapStore,
    repo: StageRepo,
    tmp_path: Path,
    files: dict[str, str | bytes | None] | Callable[[datetime], dict[str, Any]],
    **outputs: Any,
) -> tuple[StageJobRun, int]:
    now = datetime.now(UTC)
    folders, number = prepare_run(store, repo, tmp_path, now=now)
    given = files(now) if callable(files) else files
    hand_over(folders, given, **outputs)
    return publish_stage_job(store, folders, repo=STAGE_REPO, item=number, now=now), number


def _ended(store: InMemoryRoadmapStore, repo: StageRepo, number: int) -> tuple[Any, ...]:
    """The class that the item records, its Status, and the branches of `origin`."""
    item = store.item(number)
    assert item is not None
    return (
        item.job_record.get(StageRecordKey.FAILED_CLASS),
        item.status,
        repo.origin_git("branch", "--format=%(refname:short)").split(),
    )


def _plan(now: datetime) -> dict[str, Any]:
    return dict(plan_files(now.date()))


# The end of a refused plan: exit 1, the class `plan_defect`, the Status as it was, and no branch.
REFUSED = (StageJobExit.FAILURE, (FailureClass.PLAN_DEFECT.value, "Ready", ["main"]))


def _end(
    run: StageJobRun, store: InMemoryRoadmapStore, repo: StageRepo, number: int
) -> tuple[Any, ...]:
    return (run.exit_code, _ended(store, repo, number))


def test_a_plan_that_passes_each_check_is_pushed_once(
    store: InMemoryRoadmapStore, gate_repo: StageRepo, tmp_path: Path
) -> None:
    run, number = _publish(store, gate_repo, tmp_path, _plan)

    assert run.exit_code is StageJobExit.RESULT, run
    assert _ended(store, gate_repo, number) == (None, "Ready", [BRANCH, "main"])


def test_a_path_outside_the_change_folder_is_a_plan_defect(
    store: InMemoryRoadmapStore, gate_repo: StageRepo, tmp_path: Path
) -> None:
    run, number = _publish(
        store,
        gate_repo,
        tmp_path,
        lambda now: {**_plan(now), "src/devops_cli/sample.py": "VALUE = 1\n"},
    )

    assert _end(run, store, gate_repo, number) == REFUSED


def test_a_link_in_the_change_folder_is_a_plan_defect_and_not_ci_infra(
    store: InMemoryRoadmapStore, gate_repo: StageRepo, tmp_path: Path
) -> None:
    run, number = _publish(
        store, gate_repo, tmp_path, _plan, links={f"{PHASE_ROOT}/notes.md": "/proc/self/environ"}
    )

    assert _end(run, store, gate_repo, number) == REFUSED


def test_a_mode_other_than_100644_is_a_plan_defect(
    store: InMemoryRoadmapStore, gate_repo: StageRepo, tmp_path: Path
) -> None:
    run, number = _publish(
        store, gate_repo, tmp_path, _plan, modes={f"{PHASE_ROOT}/proposal.md": 0o755}
    )

    assert _end(run, store, gate_repo, number) == REFUSED


def test_a_file_that_is_not_utf8_is_a_plan_defect(
    store: InMemoryRoadmapStore, gate_repo: StageRepo, tmp_path: Path
) -> None:
    run, number = _publish(
        store,
        gate_repo,
        tmp_path,
        lambda now: {**_plan(now), f"{PHASE_ROOT}/proposal.md": b"## Why\n\n\xff\xfe\n"},
    )

    assert _end(run, store, gate_repo, number) == REFUSED


def test_a_secret_in_a_plan_file_is_a_plan_defect(
    store: InMemoryRoadmapStore, gate_repo: StageRepo, tmp_path: Path
) -> None:
    def files(now: datetime) -> dict[str, Any]:
        plan = _plan(now)
        proposal = f"{PHASE_ROOT}/proposal.md"
        plan[proposal] = plan[proposal].replace("keeps the last comment", f"uses {SECRET}")
        return plan

    run, number = _publish(store, gate_repo, tmp_path, files)

    assert _end(run, store, gate_repo, number) == REFUSED
    item = store.item(number)
    assert item is not None
    detail = item.job_record.get(StageRecordKey.FAILED_DETAIL) or ""
    assert f"{PHASE_ROOT}/proposal.md" in detail
    assert ":7" in detail
    assert "<masked-github-token>" in detail
    assert SECRET not in detail


def test_another_date_of_the_change_is_a_plan_defect(
    store: InMemoryRoadmapStore, gate_repo: StageRepo, tmp_path: Path
) -> None:
    run, number = _publish(
        store, gate_repo, tmp_path, lambda _now: dict(plan_files(datetime(2026, 1, 2).date()))
    )

    assert _end(run, store, gate_repo, number) == REFUSED


def test_a_refusal_of_openspec_validate_is_a_plan_defect(
    store: InMemoryRoadmapStore,
    gate_repo: StageRepo,
    tmp_path: Path,
    openspec_fake: OpenSpecFake,
) -> None:
    openspec_fake.script(
        validate_args(PHASE_CHANGE),
        1,
        validation_report(("ERROR", "A requirement has no scenario"), valid=False),
    )

    run, number = _publish(store, gate_repo, tmp_path, _plan)

    assert _end(run, store, gate_repo, number) == REFUSED


@pytest.mark.parametrize(
    "outcome",
    [{"end": "premise_false"}, {"end": "ended", "trace": "the tools that the agent ran"}],
)
def test_an_outcome_outside_its_model_is_a_plan_defect_that_returns_no_item(
    store: InMemoryRoadmapStore, gate_repo: StageRepo, tmp_path: Path, outcome: dict[str, str]
) -> None:
    run, number = _publish(store, gate_repo, tmp_path, _plan, outcome=outcome)

    assert _end(run, store, gate_repo, number) == REFUSED


def test_a_patch_over_its_limit_is_a_plan_defect(
    store: InMemoryRoadmapStore, gate_repo: StageRepo, tmp_path: Path
) -> None:
    now = datetime.now(UTC)
    folders, number = prepare_run(store, gate_repo, tmp_path, now=now)
    hand_over(folders, _plan(now))
    (folders.out / CONST_ROADMAP_STAGE_PLAN_PATCH_FILE).write_bytes(
        b"x" * (CONST_ROADMAP_PHASE_PATCH_MAX_BYTES + 1)
    )

    run = publish_stage_job(store, folders, repo=STAGE_REPO, item=number, now=now)

    assert _end(run, store, gate_repo, number) == REFUSED


def test_a_state_of_another_item_is_a_plan_defect(
    store: InMemoryRoadmapStore, gate_repo: StageRepo, tmp_path: Path
) -> None:
    now = datetime.now(UTC)
    folders, number = prepare_run(store, gate_repo, tmp_path, now=now)
    hand_over(folders, _plan(now))
    path = folders.state / CONST_ROADMAP_PHASE_STATE_FILE
    state = json.loads(path.read_text(encoding="utf-8"))
    path.write_text(json.dumps({**state, "item": number + 1}), encoding="utf-8")

    run = publish_stage_job(store, folders, repo=STAGE_REPO, item=number, now=now)

    assert _end(run, store, gate_repo, number) == REFUSED


def test_a_missing_tool_is_ci_infra(
    store: InMemoryRoadmapStore,
    gate_repo: StageRepo,
    tmp_path: Path,
    openspec_fake: OpenSpecFake,
) -> None:
    now = datetime.now(UTC)
    folders, number = prepare_run(store, gate_repo, tmp_path, now=now)
    hand_over(folders, _plan(now))
    openspec_fake.installed = False

    run = publish_stage_job(store, folders, repo=STAGE_REPO, item=number, now=now)

    assert run.exit_code is StageJobExit.EVICTED
    assert _ended(store, gate_repo, number) == (FailureClass.CI_INFRA.value, "Ready", ["main"])


def test_a_report_with_an_info_line_only_is_a_plan_defect(
    store: InMemoryRoadmapStore,
    gate_repo: StageRepo,
    tmp_path: Path,
    openspec_fake: OpenSpecFake,
) -> None:
    """OpenSpec reports a delta that archive refuses as INFO with exit 0 (#3482)."""
    openspec_fake.script(
        validate_args(PHASE_CHANGE),
        0,
        validation_report(("INFO", "The delta removes the last requirement"), valid=True),
    )

    run, number = _publish(store, gate_repo, tmp_path, _plan)

    assert _end(run, store, gate_repo, number) == REFUSED


def test_publish_runs_openspec_validate_and_no_other_openspec_command(
    store: InMemoryRoadmapStore,
    gate_repo: StageRepo,
    tmp_path: Path,
    openspec_fake: OpenSpecFake,
) -> None:
    run, _number = _publish(store, gate_repo, tmp_path, _plan)

    assert run.exit_code is StageJobExit.RESULT
    # The tool sets its own `config` keys first, in the scratch home of the run.
    runs = [call.argv for call in openspec_fake.calls if call.argv[0] != "config"]
    assert runs == [validate_args(PHASE_CHANGE)]


def test_push_plan_empty_files_and_publish_refused_error(
    store: InMemoryRoadmapStore,
    gate_repo: StageRepo,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Empty plan files in `push_plan` raise `RoadmapStageError`, and `PublishRefusedError` from
    `publish_branch` in `stage_job_phases._Publish.push` becomes a plan defect (#11064)."""
    from devops_cli.exceptions.roadmap import PublishRefusedError, RoadmapStageError
    from devops_cli.roadmap.stage import stage_job_phases, stage_phases

    with pytest.raises(RoadmapStageError, match="no"):
        stage_phases.push_plan(
            STAGE_REPO,
            issue=1,
            branch="feat/1-empty",
            files={},
            staged=gate_repo.origin_git("rev-parse", "main"),
            message="docs: empty plan",
            identity=("bot[bot]", "bot@example.com"),
        )

    def refuse(*_args: object, **_kwargs: object) -> None:
        raise PublishRefusedError("blocked by safety check")

    monkeypatch.setattr(stage_job_phases, "publish_branch", refuse)
    run, number = _publish(store, gate_repo, tmp_path, _plan)
    assert _end(run, store, gate_repo, number) == REFUSED
