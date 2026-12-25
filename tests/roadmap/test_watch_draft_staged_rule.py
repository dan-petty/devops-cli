"""Tests for the #5505 `watch` Staged single-path rule, draft route, cycle cap,
`[skip ci]` guard, `--dry-run`, and retryable exit code 75 (#5505)."""

from __future__ import annotations

import json
import logging
from http import HTTPStatus
from pathlib import Path
from typing import Any

import pytest
from gidgethub import BadRequest, GitHubBroken, HTTPException

from devops_cli.config.constants import (
    CONST_EXIT_TEMPFAIL,
    CONST_ROADMAP_STATUS_BLOCKED,
    CONST_ROADMAP_WATCH_LEDGER_FILENAME,
)
from devops_cli.exceptions import DevOpsCLIError
from devops_cli.exceptions.git import GitHubOperationError, GitHubRateLimitError
from devops_cli.github.check_verdict import CheckBucket, PRCheckItem
from devops_cli.github.error_classifier import classify_http_error
from devops_cli.roadmap.failure import ACTION_BY_CLASS, FailureAction, FailureClass
from devops_cli.roadmap.stage.stage_size import StageSize
from devops_cli.roadmap.steps.ready import mark_ready
from devops_cli.roadmap.steps.watch import (
    DueStep,
    WatchState,
    due_steps,
    increment_watch_cycles,
    is_app_bot_author,
    verdict,
    watch_cycles,
)
from devops_cli.roadmap.stores.store import (
    ImplementRecordKey,
    ItemField,
    StageRecordKey,
    WatchRecordKey,
)
from devops_cli.roadmap.watch_row import WatchRoundResult, watch_round
from tests.support.fakes.github import (
    GitHubApiFake,
    github_json,
    route_compare_files,
    route_file,
)
from tests.support.fakes.process import ProcessAnswer, ProcessFake
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.roadmap_run import NOW, REPO

pytestmark = pytest.mark.usefixtures("keyring_store", "cluster")

HEAD_FAIL = "1" * 40
HEAD_PASS = "3" * 40
PLAN_BODY = "The plan of the item: the change folder and its tasks."


def _graphql_pr_node(
    number: int,
    head: str,
    *,
    is_draft: bool = False,
    mergeable: str = "MERGEABLE",
    author: str = "devops-cli-service[bot]",
    check_state: str = "FAILURE",
    check_conclusion: str = "FAILURE",
    check_name: str = "Tests & Coverage",
    body: str = "",
    title: str = "feat: test",
    head_ref: str | None = None,
) -> dict[str, Any]:
    return {
        "number": number,
        "title": title,
        "body": body,
        "isDraft": is_draft,
        "labels": {"nodes": []},
        "mergeable": mergeable,
        "headRefOid": head,
        "headRefName": head_ref,
        "baseRefName": "main",
        "author": {"login": author},
        "commits": {
            "nodes": [
                {
                    "commit": {
                        "oid": head,
                        "message": title,
                        "statusCheckRollup": {
                            "state": check_state,
                            "contexts": {
                                "nodes": [
                                    {
                                        "__typename": "CheckRun",
                                        "name": check_name,
                                        "status": "COMPLETED",
                                        "conclusion": check_conclusion,
                                    }
                                ]
                            },
                        },
                    }
                }
            ]
        },
    }


def _route_graphql(api: GitHubApiFake, nodes: list[dict[str, Any]]) -> None:
    api.route(
        "POST",
        "/graphql",
        github_json(
            {
                "data": {
                    "repository": {
                        "pullRequests": {
                            "nodes": nodes,
                            "pageInfo": {"hasNextPage": False, "endCursor": None},
                        }
                    }
                }
            }
        ),
    )


def _route_ready_plan(
    api: GitHubApiFake, pr_num: int, head_ref: str, head: str = HEAD_PASS
) -> None:
    api.route(
        "GET",
        f"/repos/{REPO}/pulls/{pr_num}",
        github_json(
            {
                "number": pr_num,
                "state": "open",
                "draft": True,
                "merged": False,
                "mergeable": True,
                "mergeable_state": "clean",
                "head": {"sha": head, "ref": head_ref},
                "base": {"ref": "main"},
                "title": "plan: item",
                "body": PLAN_BODY,
                "labels": [],
                "user": {"login": "devops-cli-service[bot]"},
            }
        ),
    )
    api.route(
        "GET",
        f"/repos/{REPO}/pulls/{pr_num}/reviews?per_page=100",
        github_json([]),
    )
    route_compare_files(
        api,
        REPO,
        "main",
        head,
        {"filename": "openspec/changes/1-test/tasks.md", "status": "added"},
        merge_base="c" * 40,
    )
    route_file(api, REPO, "openspec/changes/1-test/tasks.md", head, "## 1. Task\n- [ ] 1.1 Do it\n")
    api.route("GET", f"/repos/{REPO}/issues/{pr_num}/comments?per_page=100", github_json([]))


def _route_open_ready_pr(
    api: GitHubApiFake, pr_num: int, head_ref: str, head: str = HEAD_FAIL
) -> None:
    api.route(
        "GET",
        f"/repos/{REPO}/pulls/{pr_num}",
        github_json(
            {
                "number": pr_num,
                "state": "open",
                "draft": False,
                "merged": False,
                "head": {"sha": head, "ref": head_ref},
                "base": {"ref": "main"},
            }
        ),
    )


def test_watch_gives_no_ready_to_an_effort_item(
    github_api_and_gh: tuple[GitHubApiFake, ProcessFake], tmp_path: Path
) -> None:
    """When `due_jobs` names `implement` for a Staged item head (in `roadmap.implement.effort`),
    `watch` sends 0 ready requests for that green draft plan PR (#5505)."""
    api, process = github_api_and_gh
    process.answer("gh pr ready", ProcessAnswer(stdout="", returncode=0))
    store = InMemoryRoadmapStore(repo=REPO)
    issue_num = store.seed_issue(
        "Effort item",
        fields={ItemField.PRIORITY: "P2-Medium", ItemField.EFFORT: "Low"},
    )
    pr_num = store.seed_pull("plan: effort item", head_ref=f"feat/{issue_num}-effort", draft=True)
    item = store.item(issue_num)
    assert item is not None
    store.set_marks(
        item,
        {
            StageRecordKey.PR: str(pr_num),
            StageRecordKey.BRANCH: f"feat/{issue_num}-effort",
        },
    )
    _route_graphql(
        api,
        [
            _graphql_pr_node(
                number=pr_num,
                head=HEAD_PASS,
                head_ref=f"feat/{issue_num}-effort",
                is_draft=True,
                check_state="SUCCESS",
                check_conclusion="SUCCESS",
            )
        ],
    )
    _route_ready_plan(api, pr_num, f"feat/{issue_num}-effort")

    res = watch_round(
        store, repo=REPO, ledger_path=tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, now=NOW
    )

    assert res.marked_ready == ()
    assert [cmd for cmd in process.calls if cmd.argv[:3] == ("gh", "pr", "ready")] == []
    updated = store.item(issue_num)
    assert updated is not None
    assert updated.job_record.get(StageRecordKey.READY) is None


@pytest.mark.parametrize(("tasks", "ready"), [(4, False), (25, True)], ids=["low", "high"])
def test_watch_takes_the_effort_of_a_plan_that_no_round_labeled_yet_from_its_size(
    github_api_and_gh: tuple[GitHubApiFake, ProcessFake],
    tmp_path: Path,
    tasks: int,
    ready: bool,
) -> None:
    """The checks of a plan can pass before the next implement round gives its bug item an effort.
    `watch` leaves the draft to implement when the size of the plan gives an effort of the set, and
    marks it ready for G1 when the size gives `High` (#11289)."""
    api, process = github_api_and_gh
    process.answer("gh pr ready", ProcessAnswer(stdout="", returncode=0))
    store = InMemoryRoadmapStore(repo=REPO)
    issue_num = store.seed_issue(
        "Alert item",
        labels=("type/bug",),
        fields={ItemField.PRIORITY: "P2-Medium", ItemField.STATUS: "Ready"},
    )
    branch = f"fix/{issue_num}-alert"
    pr_num = store.seed_pull("plan: alert item", head_ref=branch, draft=True)
    item = store.item(issue_num)
    assert item is not None
    store.set_marks(
        item,
        {
            StageRecordKey.PR: str(pr_num),
            StageRecordKey.BRANCH: branch,
            StageRecordKey.SIZE: StageSize(tasks=tasks).record,
        },
    )
    _route_graphql(
        api,
        [
            _graphql_pr_node(
                number=pr_num,
                head=HEAD_PASS,
                head_ref=branch,
                is_draft=True,
                check_state="SUCCESS",
                check_conclusion="SUCCESS",
            )
        ],
    )
    _route_ready_plan(api, pr_num, branch)

    res = watch_round(
        store, repo=REPO, ledger_path=tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, now=NOW
    )

    assert res.marked_ready == ((pr_num,) if ready else ())


def test_watch_marks_an_effort_plan_that_names_a_workflow_file_ready(
    github_api_and_gh: tuple[GitHubApiFake, ProcessFake], tmp_path: Path
) -> None:
    """Implement writes a workflow file only after a person merges the plan, so inside the
    effort pass too, `watch` marks such a green plan draft ready for G1 (#9265)."""
    api, process = github_api_and_gh
    process.answer("gh pr ready", ProcessAnswer(stdout="", returncode=0))
    store = InMemoryRoadmapStore(repo=REPO)
    issue_num = store.seed_issue(
        "Effort item",
        fields={ItemField.PRIORITY: "P2-Medium", ItemField.EFFORT: "Low"},
    )
    branch = f"feat/{issue_num}-effort"
    pr_num = store.seed_pull("plan: effort item", head_ref=branch, draft=True)
    item = store.item(issue_num)
    assert item is not None
    store.set_marks(item, {StageRecordKey.PR: str(pr_num), StageRecordKey.BRANCH: branch})
    _route_graphql(
        api,
        [
            _graphql_pr_node(
                number=pr_num,
                head=HEAD_PASS,
                head_ref=branch,
                is_draft=True,
                check_state="SUCCESS",
                check_conclusion="SUCCESS",
            )
        ],
    )
    _route_ready_plan(api, pr_num, branch)
    change = f"{issue_num}-effort"
    api.route(
        "GET",
        f"/repos/{REPO}/contents/openspec/changes?ref={HEAD_PASS}",
        github_json([{"name": change, "type": "dir"}]),
    )
    route_file(
        api,
        REPO,
        f"openspec/changes/{change}/tasks.md",
        HEAD_PASS,
        "# Tasks\n\n- [ ] 1.1 Run the tests in `.github/workflows/example.yml`\n",
    )

    res = watch_round(
        store, repo=REPO, ledger_path=tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, now=NOW
    )

    updated = store.item(issue_num)
    assert updated is not None
    assert (res.marked_ready, updated.job_record.get(StageRecordKey.READY)) == (
        (pr_num,),
        str(pr_num),
    )


def test_a_failed_read_of_an_effort_plan_leaves_it_to_implement_and_the_round_going(
    github_api_and_gh: tuple[GitHubApiFake, ProcessFake],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """GitHub gives no answer to the read of the plan of a green effort plan draft. The row
    leaves that draft to implement for this round, and the round goes on with the next pull
    request and the fix rounds (#9273)."""
    api, process = github_api_and_gh
    process.answer("gh pr ready", ProcessAnswer(stdout="", returncode=0))
    store = InMemoryRoadmapStore(repo=REPO)
    pulls = []
    for title, effort in (("Unread plan", "Low"), ("High effort plan", "High")):
        issue = store.seed_issue(
            title, fields={ItemField.PRIORITY: "P2-Medium", ItemField.EFFORT: effort}
        )
        branch = f"feat/{issue}-plan"
        pull = store.seed_pull(f"plan: {title}", head_ref=branch, draft=True)
        item = store.item(issue)
        assert item is not None
        store.set_marks(item, {StageRecordKey.PR: str(pull), StageRecordKey.BRANCH: branch})
        _route_ready_plan(api, pull, branch)
        pulls.append((issue, pull, branch))
    _route_graphql(
        api,
        [
            _graphql_pr_node(
                number=pull,
                head=HEAD_PASS,
                head_ref=branch,
                is_draft=True,
                check_state="SUCCESS",
                check_conclusion="SUCCESS",
            )
            for _, pull, branch in pulls
        ],
    )
    api.route(
        "GET",
        f"/repos/{REPO}/contents/openspec/changes?ref={HEAD_PASS}",
        github_json({"message": "Bad Gateway"}, status=502),
    )
    fix_rounds = _counted_fix_rounds(monkeypatch)

    with caplog.at_level(logging.WARNING, logger="devops_cli.roadmap.watch_row"):
        res = watch_round(
            store, repo=REPO, ledger_path=tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, now=NOW
        )

    (unread, _, _), (_, marked, _) = pulls
    held = store.item(unread)
    assert held is not None
    warned = [record.getMessage() for record in caplog.records]
    assert (res.marked_ready, held.job_record.get(StageRecordKey.READY), fix_rounds) == (
        (marked,),
        None,
        [REPO],
    )
    assert any("cannot read the plan" in message for message in warned)


def test_watch_marks_plan_ready_outside_effort_pass(
    github_api_and_gh: tuple[GitHubApiFake, ProcessFake], tmp_path: Path
) -> None:
    """Outside `roadmap.implement.effort` (e.g. `Effort: High`), `due_jobs` names no implement
    step and `watch` marks the green plan PR ready (#5505)."""
    api, process = github_api_and_gh
    process.answer("gh pr ready", ProcessAnswer(stdout="", returncode=0))
    store = InMemoryRoadmapStore(repo=REPO)
    issue_num = store.seed_issue(
        "High effort plan",
        fields={ItemField.PRIORITY: "P2-Medium", ItemField.EFFORT: "High"},
    )
    pr_num = store.seed_pull("plan: high effort", head_ref=f"feat/{issue_num}-high", draft=True)
    item = store.item(issue_num)
    assert item is not None
    store.set_marks(
        item,
        {
            StageRecordKey.PR: str(pr_num),
            StageRecordKey.BRANCH: f"feat/{issue_num}-high",
        },
    )
    _route_graphql(
        api,
        [
            _graphql_pr_node(
                number=pr_num,
                head=HEAD_PASS,
                head_ref=f"feat/{issue_num}-high",
                is_draft=True,
                check_state="SUCCESS",
                check_conclusion="SUCCESS",
            )
        ],
    )
    _route_ready_plan(api, pr_num, f"feat/{issue_num}-high")

    res = watch_round(
        store, repo=REPO, ledger_path=tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, now=NOW
    )

    assert pr_num in res.marked_ready
    assert len([cmd for cmd in process.calls if cmd.argv[:3] == ("gh", "pr", "ready")]) == 1
    updated = store.item(issue_num)
    assert updated is not None
    assert updated.job_record.get(StageRecordKey.READY) == str(pr_num)


def test_watch_drafts_ready_bot_pr_on_failed_required_check_and_increments_cycles(
    github_api_and_gh: tuple[GitHubApiFake, ProcessFake], tmp_path: Path
) -> None:
    """A ready bot PR with a failed required check is converted to draft and increments
    `watch.cycles` (#5505)."""
    api, process = github_api_and_gh
    process.answer("gh pr ready", ProcessAnswer(stdout="", returncode=0))
    store = InMemoryRoadmapStore(repo=REPO)
    issue_num = store.seed_issue("Broken ready PR", fields={ItemField.PRIORITY: "P1-High"})
    pr_num = store.seed_pull("feat: delivery", head_ref=f"feat/{issue_num}-broken", draft=False)
    _route_graphql(
        api,
        [
            _graphql_pr_node(
                number=pr_num,
                head=HEAD_FAIL,
                head_ref=f"feat/{issue_num}-broken",
                is_draft=False,
                body=f"Closes #{issue_num}",
                check_state="FAILURE",
                check_conclusion="FAILURE",
                check_name="Tests & Coverage",
            )
        ],
    )
    _route_open_ready_pr(api, pr_num, f"feat/{issue_num}-broken")

    res = watch_round(
        store, repo=REPO, ledger_path=tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, now=NOW
    )

    assert pr_num in res.marked_draft
    draft_cmds = [
        cmd
        for cmd in process.calls
        if cmd.argv[:3] == ("gh", "pr", "ready") and "--undo" in cmd.argv
    ]
    assert len(draft_cmds) == 1
    updated = store.item(issue_num)
    assert updated is not None
    assert watch_cycles(updated.job_record, pr_num) == 1


def _ready_bot_pull_with_failed_check(store: InMemoryRoadmapStore, title: str) -> tuple[int, int]:
    """An item and its ready bot delivery pull request: the item and the pull request."""
    issue = store.seed_issue(title, fields={ItemField.PRIORITY: "P1-High"})
    return issue, store.seed_pull(f"feat: {title}", head_ref=f"feat/{issue}-broken", draft=False)


def _failed_check_node(issue: int, pull: int) -> dict[str, Any]:
    return _graphql_pr_node(
        number=pull,
        head=HEAD_FAIL,
        head_ref=f"feat/{issue}-broken",
        is_draft=False,
        body=f"Closes #{issue}",
    )


def _counted_fix_rounds(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """The repository of each fix round of the row, which still runs the real round."""
    from devops_cli.roadmap import watch_row

    rounds: list[str] = []
    fix_round = watch_row.run_fix_checks_round

    def counted(repo: str, *args: Any, **kwargs: Any) -> Any:
        rounds.append(repo)
        return fix_round(repo, *args, **kwargs)

    monkeypatch.setattr(watch_row, "run_fix_checks_round", counted)
    return rounds


def test_a_ready_bot_pull_whose_head_moved_before_the_draft_mark_leaves_the_round_going(
    github_api_and_gh: tuple[GitHubApiFake, ProcessFake],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A push after the read of the round moves the head of a ready bot pull request. The row
    sends no draft mark and adds no cycle for it, and the round goes on with the next pull
    request and the fix rounds (#9273)."""
    api, process = github_api_and_gh
    process.answer("gh pr ready", ProcessAnswer(stdout="", returncode=0))
    store = InMemoryRoadmapStore(repo=REPO)
    moved_issue, moved = _ready_bot_pull_with_failed_check(store, "Moved")
    next_issue, following = _ready_bot_pull_with_failed_check(store, "Next")
    _route_graphql(
        api,
        [_failed_check_node(moved_issue, moved), _failed_check_node(next_issue, following)],
    )
    _route_open_ready_pr(api, moved, f"feat/{moved_issue}-broken", head=HEAD_PASS)
    _route_open_ready_pr(api, following, f"feat/{next_issue}-broken")
    fix_rounds = _counted_fix_rounds(monkeypatch)

    res = watch_round(
        store, repo=REPO, ledger_path=tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, now=NOW
    )

    undone = [
        cmd.argv[3]
        for cmd in process.calls
        if cmd.argv[:3] == ("gh", "pr", "ready") and "--undo" in cmd.argv
    ]
    cycles = []
    for issue, pull in ((moved_issue, moved), (next_issue, following)):
        updated = store.item(issue)
        assert updated is not None
        cycles.append(watch_cycles(updated.job_record, pull))
    assert (res.marked_draft, undone, cycles, fix_rounds) == (
        (following,),
        [str(following)],
        [0, 1],
        [REPO],
    )


def test_watch_drafts_ready_bot_pr_on_conflict_and_increments_cycles(
    github_api_and_gh: tuple[GitHubApiFake, ProcessFake], tmp_path: Path
) -> None:
    """A ready bot PR with a merge conflict is converted to draft and increments `watch.cycles` (#5505)."""
    api, process = github_api_and_gh
    process.answer("gh pr ready", ProcessAnswer(stdout="", returncode=0))
    store = InMemoryRoadmapStore(repo=REPO)
    issue_num = store.seed_issue("Conflicting ready PR", fields={ItemField.PRIORITY: "P1-High"})
    pr_num = store.seed_pull("feat: delivery", head_ref=f"feat/{issue_num}-conflict", draft=False)
    _route_graphql(
        api,
        [
            _graphql_pr_node(
                number=pr_num,
                head=HEAD_FAIL,
                head_ref=f"feat/{issue_num}-conflict",
                is_draft=False,
                mergeable="CONFLICTING",
                body=f"Closes #{issue_num}",
                check_state="SUCCESS",
                check_conclusion="SUCCESS",
            )
        ],
    )
    _route_open_ready_pr(api, pr_num, f"feat/{issue_num}-conflict")

    res = watch_round(
        store, repo=REPO, ledger_path=tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, now=NOW
    )

    assert pr_num in res.marked_draft
    draft_cmds = [
        cmd
        for cmd in process.calls
        if cmd.argv[:3] == ("gh", "pr", "ready") and "--undo" in cmd.argv
    ]
    assert len(draft_cmds) == 1
    updated = store.item(issue_num)
    assert updated is not None
    assert watch_cycles(updated.job_record, pr_num) == 1


@pytest.mark.parametrize(
    "mergeable", ["MERGEABLE", "CONFLICTING"], ids=["failed-check", "conflict"]
)
def test_watch_leaves_person_pr_ready_with_zero_draft_requests(
    github_api_and_gh: tuple[GitHubApiFake, ProcessFake], tmp_path: Path, mergeable: str
) -> None:
    """A ready PR of a person never converts to draft and never increments `watch.cycles` (#5505)."""
    api, process = github_api_and_gh
    process.answer("gh pr ready", ProcessAnswer(stdout="", returncode=0))
    store = InMemoryRoadmapStore(repo=REPO)
    issue_num = store.seed_issue("Person PR", fields={ItemField.PRIORITY: "P1-High"})
    pr_num = store.seed_pull("feat: human", head_ref=f"feat/{issue_num}-human", draft=False)
    _route_graphql(
        api,
        [
            _graphql_pr_node(
                number=pr_num,
                head=HEAD_FAIL,
                head_ref=f"feat/{issue_num}-human",
                is_draft=False,
                author="alice",
                mergeable=mergeable,
                body=f"Closes #{issue_num}",
                check_state="FAILURE",
                check_conclusion="FAILURE",
            )
        ],
    )
    if mergeable == "CONFLICTING":
        api.route(
            "POST", f"/repos/{REPO}/issues/{pr_num}/comments", github_json({"id": 1}, status=201)
        )

    res = watch_round(
        store, repo=REPO, ledger_path=tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, now=NOW
    )

    assert res.marked_draft == ()
    assert [cmd for cmd in process.calls if cmd.argv[:3] == ("gh", "pr", "ready")] == []
    updated = store.item(issue_num)
    assert updated is not None
    assert watch_cycles(updated.job_record, pr_num) == 0


def test_watch_stops_on_fourth_cycle_with_person_action(
    github_api_and_gh: tuple[GitHubApiFake, ProcessFake], tmp_path: Path
) -> None:
    """When `watch.cycles` is 3 and a required check fails again, `watch` sends 0 draft requests
    and writes a stop whose class has the action waiting on a person (#5505)."""
    api, process = github_api_and_gh
    process.answer("gh pr ready", ProcessAnswer(stdout="", returncode=0))
    store = InMemoryRoadmapStore(repo=REPO)
    issue_num = store.seed_issue("Cap PR", fields={ItemField.PRIORITY: "P1-High"})
    pr_num = store.seed_pull("feat: delivery", head_ref=f"feat/{issue_num}-cap", draft=False)
    item = store.item(issue_num)
    assert item is not None
    store.set_marks(item, {WatchRecordKey.CYCLES: json.dumps({str(pr_num): 3})})
    _route_graphql(
        api,
        [
            _graphql_pr_node(
                number=pr_num,
                head=HEAD_FAIL,
                head_ref=f"feat/{issue_num}-cap",
                is_draft=False,
                body=f"Closes #{issue_num}",
                check_state="FAILURE",
                check_conclusion="FAILURE",
            )
        ],
    )

    res = watch_round(
        store, repo=REPO, ledger_path=tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, now=NOW
    )

    assert res.marked_draft == ()
    assert [cmd for cmd in process.calls if cmd.argv[:3] == ("gh", "pr", "ready")] == []
    updated = store.item(issue_num)
    assert updated is not None
    assert updated.status == CONST_ROADMAP_STATUS_BLOCKED
    assert updated.job_record.get(ImplementRecordKey.STOPPED)
    failure_val = updated.job_record.get(ImplementRecordKey.FAILURE)
    assert failure_val is not None
    assert ACTION_BY_CLASS[FailureClass(failure_val)] is FailureAction.WAIT
    assert updated.job_record.get(ImplementRecordKey.LEFT_ACTION) == FailureAction.WAIT.value


def test_watch_dry_run_names_planned_draft_with_zero_requests(
    github_api_and_gh: tuple[GitHubApiFake, ProcessFake],
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """`watch` with `dry_run=True` on a ready bot PR with a failed required check records 0
    requests and names the planned `draft` action (#5505)."""
    api, process = github_api_and_gh
    store = InMemoryRoadmapStore(repo=REPO)
    state = WatchState(
        pull=101,
        head_sha=HEAD_FAIL,
        draft=False,
        is_bot=True,
        checks=(PRCheckItem(name="Tests & Coverage", bucket=CheckBucket.FAIL, state="failure"),),
    )

    with caplog.at_level(logging.INFO):
        res: WatchRoundResult = watch_round(
            store,
            repo=REPO,
            ledger_path=tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME,
            dry_run=True,
            dry_run_states=(state,),
        )

    assert api.sent == []
    assert process.calls == []
    assert 101 in res.planned_draft
    assert any("draft" in record.getMessage() for record in caplog.records)


def test_watch_keeps_skip_ci_guard() -> None:
    """A head tip commit holding `[skip ci]` produces no verdict and no due steps (#5505)."""
    state = WatchState(
        pull=101,
        head_sha=HEAD_FAIL,
        draft=False,
        is_bot=True,
        commit_message="chore: wip [skip ci]",
        checks=(PRCheckItem(name="Tests & Coverage", bucket=CheckBucket.FAIL, state="failure"),),
    )
    assert verdict(state) is None
    assert due_steps(state) == ()


def test_watch_returns_exit_75_on_write_hold_with_no_other_write(
    github_api_and_gh: tuple[GitHubApiFake, ProcessFake], tmp_path: Path
) -> None:
    """When `mark_draft` hits a retryable GraphQL hold error, `watch` raises exit code 75
    (`CONST_EXIT_TEMPFAIL`) and records no other write for that pull request (#5505)."""
    api, process = github_api_and_gh
    process.answer(
        "gh pr ready",
        ProcessAnswer(
            stdout="", stderr="GraphQL error: try again later (rate limit)", returncode=1
        ),
    )
    store = InMemoryRoadmapStore(repo=REPO)
    issue_num = store.seed_issue("Hold PR", fields={ItemField.PRIORITY: "P1-High"})
    pr_num = store.seed_pull("feat: hold", head_ref=f"feat/{issue_num}-hold", draft=False)
    _route_graphql(
        api,
        [
            _graphql_pr_node(
                number=pr_num,
                head=HEAD_FAIL,
                head_ref=f"feat/{issue_num}-hold",
                is_draft=False,
                body=f"Closes #{issue_num}",
                check_state="FAILURE",
                check_conclusion="FAILURE",
            )
        ],
    )
    _route_open_ready_pr(api, pr_num, f"feat/{issue_num}-hold")

    with pytest.raises(DevOpsCLIError) as exc_info:
        watch_round(
            store, repo=REPO, ledger_path=tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, now=NOW
        )

    assert exc_info.value.exit_code == CONST_EXIT_TEMPFAIL
    updated = store.item(issue_num)
    assert updated is not None
    assert watch_cycles(updated.job_record, pr_num) == 0
    assert updated.status != CONST_ROADMAP_STATUS_BLOCKED


def test_watch_ignores_non_required_failed_check_on_ready_bot_pr() -> None:
    """When `required_checks` is given, only a required failed check drafts a ready bot PR."""
    optional_only = WatchState(
        pull=101,
        head_sha=HEAD_FAIL,
        draft=False,
        is_bot=True,
        required_checks=frozenset({"Tests & Coverage"}),
        checks=(PRCheckItem(name="optional-check", bucket=CheckBucket.FAIL, state="failure"),),
    )
    required_fail = WatchState(
        pull=101,
        head_sha=HEAD_FAIL,
        draft=False,
        is_bot=True,
        required_checks=frozenset({"Tests & Coverage"}),
        checks=(PRCheckItem(name="Tests & Coverage", bucket=CheckBucket.FAIL, state="failure"),),
    )
    assert due_steps(optional_only) == ()
    assert due_steps(required_fail) == (DueStep.DRAFT,)


def test_is_app_bot_author_and_cycle_map_edge_formats(config: Any) -> None:
    """`is_app_bot_author` respects `service.github_app.slug`, and `watch_cycles` /
    `increment_watch_cycles` handle legacy ints, whitespace, invalid JSON, and lists (#5505)."""
    config(service={"github_app": {"slug": "my-roadmap-app"}})
    assert is_app_bot_author("my-roadmap-app[bot]") is True
    assert is_app_bot_author("app/my-roadmap-app") is True
    assert is_app_bot_author("other[bot]") is False

    assert watch_cycles({WatchRecordKey.CYCLES: "   "}, 99) == 0
    assert watch_cycles({WatchRecordKey.CYCLES: "3"}, 99) == 3
    assert json.loads(increment_watch_cycles({WatchRecordKey.CYCLES: "3"}, 99)) == {"99": 4}
    assert json.loads(increment_watch_cycles({WatchRecordKey.CYCLES: "{bad"}, 99)) == {"99": 1}
    assert json.loads(increment_watch_cycles({WatchRecordKey.CYCLES: "[1, 2]"}, 99)) == {"99": 1}


def _refused_read(error: HTTPException) -> GitHubOperationError:
    """The error that the client raises for a read of a pull request that GitHub answered with
    `error`. The number of the pull request holds the digits 502."""
    return classify_http_error(error, method="GET", path=f"/repos/{REPO}/pulls/15029")


def test_mark_ready_check_head_maps_rate_limit_and_retryable_errors_to_exit_75(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`mark_ready` maps rate limits and retryable 5xx from `get_pull_status` to `CONST_EXIT_TEMPFAIL`
    (#5505)."""

    class _FakeClient:
        def __init__(self, err: Exception) -> None:
            self._err = err

        def get_pull_status(self, _repo: str, _pull: int) -> Any:
            raise self._err

    class _FakeSession:
        def __init__(self, err: Exception) -> None:
            self.client = _FakeClient(err)

    for err, expected in (
        (GitHubRateLimitError("rate limited"), CONST_EXIT_TEMPFAIL),
        (_refused_read(GitHubBroken(HTTPStatus.BAD_GATEWAY)), CONST_EXIT_TEMPFAIL),
        (_refused_read(BadRequest(HTTPStatus.UNPROCESSABLE_ENTITY)), 1),
    ):
        monkeypatch.setattr(
            "devops_cli.roadmap.steps.ready.get_github_session",
            lambda _err=err: _FakeSession(_err),
        )
        with pytest.raises(DevOpsCLIError) as exc_info:
            mark_ready(REPO, 42, expected_head=HEAD_FAIL, force=True)
        assert exc_info.value.exit_code == expected
