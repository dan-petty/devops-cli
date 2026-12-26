"""`devops roadmap step cleanup`: delete the branches that no unit of work holds (#5026).

The step runs in the `cleanup` row of the status lane. It deletes an orphan branch only after the
age limit and with no live unit, leases the judged commit on each delete, deletes the App-only
branches of closed items and the empty ones of items that are not Ready, deletes the closed plan
branch of a started item, and judges a closed plan one time. The stage row only plans.
"""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

import pytest
from typer.testing import CliRunner

from devops_cli.exceptions import (
    GitHubOperationError,
    GitHubRateLimitError,
    GitOperationError,
    RoadmapStageError,
    SharedStateUnavailableError,
)
from devops_cli.main import app
from devops_cli.roadmap.stage import stage as stage_module
from devops_cli.roadmap.steps import cleanup as cleanup_module
from devops_cli.roadmap.steps.cleanup import CleanupAction, run_cleanup
from devops_cli.roadmap.stores.store import (
    GitHubState,
    ImplementRecordKey,
    ItemField,
    StageRecordKey,
)
from devops_cli.telemetry.instruments import ROADMAP_ISSUE_BRANCHES
from tests.support.fakes.github import API, github_json
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.roadmap_stage import STAGE_NAME, STAGE_REPO, StageRepo, seed_stageable

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.support.fakes.github import GitHubApiFake
    from tests.support.fakes.otlp import FakeCollector

pytestmark = [pytest.mark.usefixtures("keyring_store"), pytest.mark.live("git")]

NOW = datetime(2026, 12, 3, 12, 0, tzinfo=UTC)
BRANCH = "fix/1-the-job-drops-a-comment"
OTHER_BRANCH = "fix/2-the-job-loses-a-label"


@pytest.fixture(autouse=True)
def forget_sent_branches() -> None:
    """A new process has sent no branch count."""
    cleanup_module._sent_issue_branches.clear()


@pytest.fixture
def store() -> InMemoryRoadmapStore:
    return InMemoryRoadmapStore(repo=STAGE_REPO)


def _branches(repo: StageRepo) -> list[str]:
    return repo.origin_git("branch", "--format=%(refname:short)").split()


def _mark(branch: str, age: timedelta) -> str:
    return json.dumps({"branch": branch, "time": (NOW - age).isoformat()})


def _item(
    store: InMemoryRoadmapStore, status: str = "New", *, title: str = "fix(roadmap): a"
) -> int:
    return store.seed_issue(title, fields={ItemField.STATUS: status, ItemField.PRIORITY: "P1-High"})


def _closed(store: InMemoryRoadmapStore, title: str) -> int:
    return store.seed_issue(title, state=GitHubState.CLOSED, fields={ItemField.PRIORITY: "P1-High"})


def _mark_item(store: InMemoryRoadmapStore, number: int, marks: dict[StageRecordKey, str]) -> None:
    item = store.item(number)
    assert item is not None
    store.set_marks(item, marks)


def _actions(result: cleanup_module.CleanupResult) -> list[tuple[str, str | None]]:
    return [(line.action.value, line.branch) for line in result.lines]


def _run(
    store: InMemoryRoadmapStore, repo: StageRepo, *, confirm: bool = True
) -> cleanup_module.CleanupResult:
    return run_cleanup(store, repo=STAGE_REPO, source=repo.clone, now=NOW, confirm=confirm)


# ── The orphan rule ───────────────────────────────────────────────────────────


def test_an_orphan_branch_goes_only_after_one_hour(
    store: InMemoryRoadmapStore, stage_repo: StageRepo
) -> None:
    old, young = _item(store), _item(store, title="fix(roadmap): b")
    _mark_item(store, old, {StageRecordKey.PENDING: _mark(BRANCH, timedelta(seconds=3700))})
    _mark_item(store, young, {StageRecordKey.PENDING: _mark(OTHER_BRANCH, timedelta(seconds=1800))})
    stage_repo.push_branch(BRANCH, author=STAGE_NAME)
    stage_repo.push_branch(OTHER_BRANCH, author=STAGE_NAME)

    result = _run(store, stage_repo)

    assert (_branches(stage_repo), sorted(_actions(result))) == (
        [OTHER_BRANCH, "main"],
        [("deleted", BRANCH), ("too_young", OTHER_BRANCH)],
    )


def test_an_orphan_of_an_item_that_a_stage_job_holds_stays(
    store: InMemoryRoadmapStore, stage_repo: StageRepo
) -> None:
    number = _item(store)
    _mark_item(
        store,
        number,
        {
            StageRecordKey.PENDING: _mark(BRANCH, timedelta(hours=3)),
            StageRecordKey.JOB: "stage-job-1",
        },
    )
    stage_repo.push_branch(BRANCH, author=STAGE_NAME)

    result = _run(store, stage_repo)

    assert (_branches(stage_repo), _actions(result)) == ([BRANCH, "main"], [("live", BRANCH)])


def test_a_moved_tip_makes_the_lease_refuse_the_delete(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    number = _item(store)
    _mark_item(store, number, {StageRecordKey.PENDING: _mark(BRANCH, timedelta(hours=3))})
    stage_repo.push_branch(BRANCH, author=STAGE_NAME)
    read = cleanup_module.read_cleanup_round

    def read_then_push(*args: object, **kwargs: object) -> object:
        """A person pushes after the read judged the branch and before the delete."""
        found = read(*args, **kwargs)  # type: ignore[arg-type]
        stage_repo.push_branch(BRANCH, author="Person")
        return found

    monkeypatch.setattr(cleanup_module, "read_cleanup_round", read_then_push)

    result = _run(store, stage_repo)

    assert (_branches(stage_repo), _actions(result)) == ([BRANCH, "main"], [("refused", BRANCH)])


def test_a_branch_with_a_foreign_commit_is_kept(
    store: InMemoryRoadmapStore, stage_repo: StageRepo
) -> None:
    number = _item(store)
    _mark_item(store, number, {StageRecordKey.PENDING: _mark(BRANCH, timedelta(hours=3))})
    stage_repo.push_branch(BRANCH, author="Person")

    result = _run(store, stage_repo)

    assert (_branches(stage_repo), [line.action for line in result.lines]) == (
        [BRANCH, "main"],
        [CleanupAction.KEPT],
    )


# ── The App-only rules ────────────────────────────────────────────────────────


def test_the_app_only_branch_of_a_closed_item_goes_and_a_branch_with_a_person_stays(
    store: InMemoryRoadmapStore, stage_repo: StageRepo
) -> None:
    _closed(store, "fix(roadmap): a")
    _closed(store, "fix(roadmap): b")
    stage_repo.push_branch(BRANCH, author=STAGE_NAME)
    stage_repo.push_branch(OTHER_BRANCH, author="Person")

    result = _run(store, stage_repo)

    assert (_branches(stage_repo), _actions(result)) == (
        [OTHER_BRANCH, "main"],
        [("deleted", BRANCH)],
    )


def test_a_branch_that_leaves_origin_mid_round_is_skipped(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """When a candidate branch is deleted from origin between read_cleanup_round and _app_only,
    the round finishes done, logs the cleanup_round record, and writes no line for it (#8895)."""
    _closed(store, "fix(roadmap): a")
    _closed(store, "fix(roadmap): b")
    stage_repo.push_branch(BRANCH, author=STAGE_NAME)
    stage_repo.push_branch(OTHER_BRANCH, author=STAGE_NAME)
    read = cleanup_module.read_cleanup_round

    def read_then_delete(*args: object, **kwargs: object) -> object:
        found = read(*args, **kwargs)  # type: ignore[arg-type]
        stage_repo.git("push", "-q", "origin", f":{BRANCH}")
        return found

    monkeypatch.setattr(cleanup_module, "read_cleanup_round", read_then_delete)

    with caplog.at_level(logging.INFO, logger=cleanup_module.__name__):
        result = _run(store, stage_repo)

    assert result.status == "done"
    assert (_branches(stage_repo), _actions(result)) == (
        ["main"],
        [("deleted", OTHER_BRANCH)],
    )
    assert any("The cleanup row of " in r.message for r in caplog.records)


def test_a_fetch_failure_for_a_branch_that_origin_holds_fails_the_round(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """When branch_authors fails for a branch that origin still holds, run_cleanup fails the
    round and logs no cleanup_round record (#8895)."""
    _closed(store, "fix(roadmap): a")
    stage_repo.push_branch(BRANCH, author=STAGE_NAME)

    def _boom(*_args: object, **_kwargs: object) -> list[str]:
        raise GitOperationError("transport failure", operation="stage")

    monkeypatch.setattr(stage_module, "branch_authors", _boom)

    with (
        caplog.at_level(logging.INFO, logger=cleanup_module.__name__),
        pytest.raises(GitOperationError, match="transport failure"),
    ):
        _run(store, stage_repo)

    assert _branches(stage_repo) == [BRANCH, "main"]
    assert not any("The cleanup row of " in r.message for r in caplog.records)


def test_a_branch_with_an_open_pull_request_stays(
    store: InMemoryRoadmapStore, stage_repo: StageRepo
) -> None:
    _closed(store, "fix(roadmap): a")
    store.seed_pull("fix(roadmap): a", head_ref=BRANCH, draft=True)
    stage_repo.push_branch(BRANCH, author=STAGE_NAME)

    result = _run(store, stage_repo)

    assert (_branches(stage_repo), _actions(result)) == ([BRANCH, "main"], [])


def test_an_empty_branch_goes_unless_its_item_is_ready_or_the_branch_holds_a_commit(
    store: InMemoryRoadmapStore, stage_repo: StageRepo
) -> None:
    _item(store, "New")
    _item(store, "Ready", title="fix(roadmap): b")
    _item(store, "New", title="fix(roadmap): c")
    third = "fix/3-the-job-loses-a-note"
    for branch in (BRANCH, OTHER_BRANCH):
        stage_repo.git("push", "-q", "origin", f"main:refs/heads/{branch}")
    stage_repo.push_branch(third, author=STAGE_NAME)

    result = _run(store, stage_repo)

    assert (_branches(stage_repo), _actions(result)) == (
        sorted([OTHER_BRANCH, third, "main"]),
        [("deleted", BRANCH)],
    )


# ── The plan and the dry run ──────────────────────────────────────────────────


def test_without_confirm_the_step_plans_and_deletes_nothing(
    store: InMemoryRoadmapStore, stage_repo: StageRepo
) -> None:
    number = _item(store)
    _mark_item(store, number, {StageRecordKey.PENDING: _mark(BRANCH, timedelta(hours=3))})
    stage_repo.push_branch(BRANCH, author=STAGE_NAME)

    result = _run(store, stage_repo, confirm=False)

    assert (_branches(stage_repo), result.status, _actions(result)) == (
        [BRANCH, "main"],
        "planned",
        [("planned", BRANCH)],
    )


def test_the_dry_run_writes_one_result_line_and_sends_no_request(
    github_api: GitHubApiFake, stage_repo: StageRepo, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(stage_repo.clone)

    outcome = CliRunner().invoke(
        app, ["roadmap", "step", "cleanup", "--repo", STAGE_REPO, "--dry-run"]
    )

    assert (outcome.exit_code, github_api.requested, json.loads(outcome.stdout)["status"]) == (
        0,
        [],
        "dry_run",
    )


# ── The closed plan ───────────────────────────────────────────────────────────


def test_a_closed_plan_is_judged_one_time(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    github_api: GitHubApiFake,
    config: Callable[..., object],
) -> None:
    config(service={"github_app": {"slug": "devops-roadmap"}})
    number = seed_stageable(store)
    pull = store.seed_pull("docs(spec): plan #1", head_ref=BRANCH)
    _mark_item(
        store,
        number,
        {
            StageRecordKey.BRANCH: BRANCH,
            StageRecordKey.PR: str(pull),
            StageRecordKey.READY: str(pull),
            StageRecordKey.SHA: "abc",
        },
    )
    github_api.route(
        "GET",
        f"/repos/{STAGE_REPO}/pulls/{pull}",
        github_json(
            {
                "state": "closed",
                "merged": False,
                "draft": False,
                "closed_at": NOW.isoformat(),
                "head": {"sha": "abc", "ref": BRANCH},
            }
        ),
    )
    store.seed_comment(pull, "The premise is false: `CONTEXT.md` says " + "so. " * 30)
    stage_repo.push_branch(BRANCH, author=STAGE_NAME)

    first = _run(store, stage_repo)
    reads = len(github_api.requested)
    second = _run(store, stage_repo)

    assert (
        CleanupAction.REJECTED in {line.action for line in first.lines},
        len(github_api.requested) - reads,
        [line.action for line in second.lines],
    ) == (True, 0, [])


# ── The closed plan branch of a started item ──────────────────────────────────


def _started_plan(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    github_api: GitHubApiFake,
    *,
    status: str = "In Progress",
    head: str | None = None,
) -> tuple[int, int]:
    """An open item of `status` whose record names a closed plan pull request and its branch on
    `origin`, with only the identity of the clone's commits on the branch."""
    number = _item(store, status)
    pull = store.seed_pull("docs(spec): plan #1", head_ref=BRANCH, state=GitHubState.CLOSED)
    _mark_item(store, number, {StageRecordKey.BRANCH: BRANCH, StageRecordKey.PR: str(pull)})
    stage_repo.push_branch(BRANCH, author=STAGE_NAME)
    sha = head or stage_repo.origin_git("rev-parse", BRANCH)
    github_api.route(
        "GET",
        f"/repos/{STAGE_REPO}/pulls/{pull}",
        github_json(
            {
                "state": "closed",
                "merged": False,
                "draft": False,
                "head": {"sha": sha, "ref": BRANCH},
            }
        ),
    )
    return number, pull


def _push_app_commit(stage_repo: StageRepo, name: str) -> None:
    """Push one more commit by the identity of the clone to `BRANCH` of `origin`."""
    stage_repo.git("switch", "-q", "-c", BRANCH, f"origin/{BRANCH}")
    (stage_repo.clone / f"{name}.txt").write_text(name, encoding="utf-8")
    stage_repo.git("add", "-A")
    stage_repo.git("-c", f"user.name={STAGE_NAME}", "commit", "-q", "-m", "work")
    stage_repo.git("push", "-q", "origin", BRANCH)
    stage_repo.git("switch", "-q", "main")
    stage_repo.git("branch", "-q", "-D", BRANCH)


def test_the_closed_plan_branch_of_a_started_item_goes(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, github_api: GitHubApiFake
) -> None:
    number, pull = _started_plan(store, stage_repo, github_api)

    result = _run(store, stage_repo)

    item = store.item(number)
    assert item is not None
    assert _branches(stage_repo) == ["main"]
    assert _actions(result) == [("deleted", BRANCH)]
    assert item.status == "In Progress"
    assert item.job_record.get(StageRecordKey.REJECTED) is None
    assert store.comments_on(number) == []
    assert github_api.requested == [f"GET {API}/repos/{STAGE_REPO}/pulls/{pull}"]


def test_a_closed_plan_branch_with_a_person_commit_stays_and_sends_no_request(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, github_api: GitHubApiFake
) -> None:
    _started_plan(store, stage_repo, github_api)
    stage_repo.push_branch(BRANCH, author="Person")

    result = _run(store, stage_repo)

    assert (BRANCH in _branches(stage_repo), github_api.requested, _actions(result)) == (
        True,
        [],
        [],
    )


def test_a_closed_plan_branch_of_a_started_item_with_an_open_pull_request_stays(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, github_api: GitHubApiFake
) -> None:
    _started_plan(store, stage_repo, github_api)
    store.seed_pull("fix(roadmap): the work", head_ref=BRANCH)

    result = _run(store, stage_repo)

    assert (BRANCH in _branches(stage_repo), github_api.requested, _actions(result)) == (
        True,
        [],
        [],
    )


def test_a_closed_plan_branch_of_a_started_item_with_a_tip_past_the_head_stays(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, github_api: GitHubApiFake
) -> None:
    _, pull = _started_plan(store, stage_repo, github_api)
    earlier = stage_repo.origin_git("rev-parse", BRANCH)
    _push_app_commit(stage_repo, "later")
    github_api.route(
        "GET",
        f"/repos/{STAGE_REPO}/pulls/{pull}",
        github_json(
            {
                "state": "closed",
                "merged": False,
                "draft": False,
                "head": {"sha": earlier, "ref": BRANCH},
            }
        ),
    )

    result = _run(store, stage_repo)
    reads = len(github_api.requested)
    _run(store, stage_repo)

    assert (BRANCH in _branches(stage_repo), _actions(result)) == (True, [])
    assert (reads, len(github_api.requested)) == (1, 1)


def test_a_closed_plan_branch_that_holds_the_delivery_stays(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, github_api: GitHubApiFake
) -> None:
    """The implement job builds on the plan branch, and a delete would lose that work (#6024)."""
    number, _ = _started_plan(store, stage_repo, github_api)
    item = store.item(number)
    assert item is not None
    store.set_marks(item, {ImplementRecordKey.BRANCH: BRANCH})

    result = _run(store, stage_repo)

    assert (BRANCH in _branches(stage_repo), _actions(result)) == (True, [])
    assert github_api.requested == []


def test_without_confirm_a_kept_tip_is_not_written(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, github_api: GitHubApiFake
) -> None:
    number, _ = _started_plan(store, stage_repo, github_api, head="another-commit")

    _run(store, stage_repo, confirm=False)

    item = store.item(number)
    assert item is not None
    assert StageRecordKey.KEPT_TIP not in item.job_record


def test_a_rate_limit_at_the_write_of_a_kept_tip_stops_the_run(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    monkeypatch: pytest.MonkeyPatch,
    github_api: GitHubApiFake,
) -> None:
    _started_plan(store, stage_repo, github_api, head="another-commit")

    def refuse(*_: object) -> None:
        raise GitHubRateLimitError("limit")

    monkeypatch.setattr(store, "set_marks", refuse)

    with pytest.raises(GitHubRateLimitError, match="limit"):
        _run(store, stage_repo)


def test_a_kept_plan_branch_with_a_new_tip_is_judged_again(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, github_api: GitHubApiFake
) -> None:
    number, _ = _started_plan(store, stage_repo, github_api)
    _mark_item(store, number, {StageRecordKey.KEPT_TIP: "an-older-tip"})

    result = _run(store, stage_repo)

    assert _actions(result) == [("deleted", BRANCH)]


def test_a_closed_plan_branch_that_changes_before_the_delete_stays(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    github_api: GitHubApiFake,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _started_plan(store, stage_repo, github_api)
    rule = cleanup_module._closed_plan_branches

    def judge_then_push(*args: object, **kwargs: object) -> object:
        found = rule(*args, **kwargs)  # type: ignore[arg-type]
        _push_app_commit(stage_repo, "later")
        return found

    monkeypatch.setattr(cleanup_module, "_closed_plan_branches", judge_then_push)

    result = _run(store, stage_repo)

    assert (BRANCH in _branches(stage_repo), _actions(result)) == (True, [("refused", BRANCH)])


@pytest.mark.parametrize("status", ["In Review", "Planned", "Blocked"])
def test_the_closed_plan_branch_rule_takes_each_started_status(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, github_api: GitHubApiFake, status: str
) -> None:
    number, _ = _started_plan(store, stage_repo, github_api, status=status)

    result = _run(store, stage_repo)

    item = store.item(number)
    assert item is not None
    assert (_actions(result), item.status) == ([("deleted", BRANCH)], status)


def test_a_rejected_plan_is_still_judged_when_the_started_item_returns(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, github_api: GitHubApiFake
) -> None:
    """The delete keeps the record of the plan, so the rejection of a person is not lost (#3503)."""
    number, _ = _started_plan(store, stage_repo, github_api)
    _run(store, stage_repo)
    started = store.item(number)
    assert started is not None
    store.set_field(started, ItemField.STATUS, "Ready")

    _run(store, stage_repo)

    item = store.item(number)
    assert item is not None
    assert (item.status, StageRecordKey.REJECTED in item.job_record) == ("New", True)
    assert len(store.comments_on(number)) == 1


def test_a_failed_read_of_a_closed_plan_fails_the_item_and_keeps_the_branch(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    monkeypatch: pytest.MonkeyPatch,
    github_api: GitHubApiFake,
) -> None:
    number, _ = _started_plan(store, stage_repo, github_api)

    def refuse(*_: object) -> None:
        raise GitHubOperationError("the read failed")

    monkeypatch.setattr(cleanup_module, "closed_plan_status", refuse)

    with pytest.raises(RoadmapStageError, match=f"#{number}"):
        _run(store, stage_repo)

    assert BRANCH in _branches(stage_repo)


@pytest.mark.parametrize(
    "error", [GitHubRateLimitError("limit"), SharedStateUnavailableError("down")]
)
def test_an_error_that_stops_the_run_is_no_failure_of_the_item(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    monkeypatch: pytest.MonkeyPatch,
    github_api: GitHubApiFake,
    error: Exception,
) -> None:
    number, _ = _started_plan(store, stage_repo, github_api)

    def stop(*_: object) -> None:
        raise error

    monkeypatch.setattr(cleanup_module, "closed_plan_status", stop)

    with pytest.raises(type(error), match=str(error)):
        _run(store, stage_repo)

    item = store.item(number)
    assert item is not None
    assert StageRecordKey.FAILED_AT not in item.job_record


@pytest.mark.parametrize("ready", [False, True])
def test_a_new_or_ready_item_keeps_the_rejected_plan_rule(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    github_api: GitHubApiFake,
    config: Callable[..., object],
    ready: bool,
) -> None:
    config(service={"github_app": {"slug": "devops-roadmap"}})
    number = seed_stageable(store) if ready else _item(store, "New")
    pull = store.seed_pull("docs(spec): plan #1", head_ref=BRANCH)
    _mark_item(
        store,
        number,
        {
            StageRecordKey.BRANCH: BRANCH,
            StageRecordKey.PR: str(pull),
            StageRecordKey.READY: str(pull),
            StageRecordKey.SHA: "abc",
        },
    )
    store.seed_comment(pull, "The premise is false: `CONTEXT.md` says " + "so. " * 30)
    stage_repo.push_branch(BRANCH, author=STAGE_NAME)
    sha = stage_repo.origin_git("rev-parse", BRANCH)
    github_api.route(
        "GET",
        f"/repos/{STAGE_REPO}/pulls/{pull}",
        github_json(
            {
                "state": "closed",
                "merged": False,
                "draft": False,
                "closed_at": NOW.isoformat(),
                "head": {"sha": sha, "ref": BRANCH},
            }
        ),
    )

    _run(store, stage_repo)

    item = store.item(number)
    assert item is not None
    assert (
        item.status,
        StageRecordKey.REJECTED in item.job_record,
        "comment" in store.writes,
    ) == ("New", True, True)


def test_a_closed_plan_branch_that_is_gone_sends_no_request(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, github_api: GitHubApiFake
) -> None:
    _started_plan(store, stage_repo, github_api)
    stage_repo.git("push", "-q", "origin", f":{BRANCH}")

    result = _run(store, stage_repo)

    assert (github_api.requested, _actions(result)) == ([], [])
    assert all(line.branch != BRANCH for line in result.lines)


def test_a_repository_with_no_issue_branch_sends_no_read_of_the_open_pull_requests(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, monkeypatch: pytest.MonkeyPatch
) -> None:
    reads: list[str] = []
    listed = store.open_pulls
    monkeypatch.setattr(store, "open_pulls", lambda: (reads.append("read"), listed())[1])

    _run(store, stage_repo)
    without = len(reads)
    stage_repo.push_branch(BRANCH, author=STAGE_NAME)
    _run(store, stage_repo)

    assert (without, len(reads)) == (0, 1)


def test_a_second_round_sends_no_request_after_a_closed_plan_branch_goes(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, github_api: GitHubApiFake
) -> None:
    _started_plan(store, stage_repo, github_api)

    first = _run(store, stage_repo)
    reads = len(github_api.requested)
    second = _run(store, stage_repo)

    assert (
        first.count(CleanupAction.DELETED),
        len(github_api.requested) - reads,
        _actions(second),
    ) == (1, 0, [])
    assert all(line.branch != BRANCH for line in second.lines)


# ── The gauge ─────────────────────────────────────────────────────────────────


def test_the_gauge_counts_the_branches_of_each_issue_and_sends_zero_once_when_they_go(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, otlp: FakeCollector
) -> None:
    _item(store)
    stage_repo.push_branch(BRANCH, author="Person")
    stage_repo.push_branch("feat/1-another-branch", author="Person")

    _run(store, stage_repo)
    first = [value for _, value in otlp.points(ROADMAP_ISSUE_BRANCHES.name)]
    stage_repo.git("push", "-q", "origin", f":{BRANCH}", ":feat/1-another-branch")
    _run(store, stage_repo)
    _run(store, stage_repo)
    sent = [value for _, value in otlp.points(ROADMAP_ISSUE_BRANCHES.name)]

    assert (first, sent[len(first) :]) == ([2.0], [0.0])
