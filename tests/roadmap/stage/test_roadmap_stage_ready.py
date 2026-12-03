"""The row `stage_ready` of the Service's status lane: a green draft pull request that the stage
job recorded is marked ready, and nothing else is (#2865).

GitHub's REST API and `gh` are faked at their edges. The pull request is read through the
session, its check runs are read through the session, and `gh pr ready` is the call that marks it.
"""

from __future__ import annotations

import json
import subprocess
from datetime import timedelta
from typing import Any

import pytest

from devops_cli.exceptions import GitHubRateLimitError, RoadmapStageError
from devops_cli.github.client import GitHubClient
from devops_cli.roadmap.implement.implement_pull import Answer, Readiness
from devops_cli.roadmap.run import MODEL_LANE_ROWS, STATUS_LANE_ROWS, JobOutcome
from devops_cli.roadmap.stage import stage_ready
from devops_cli.roadmap.stage.stage_ready import mark_stage_ready
from devops_cli.roadmap.stage.stage_verify import FIX_PLAN_LABEL
from devops_cli.roadmap.stores.store import (
    CloseReason,
    GitHubState,
    ImplementRecordKey,
    Item,
    StageRecordKey,
)
from tests.support.fakes.github import (
    GitHubApiFake,
    github_json,
    route_compare_files,
    route_file,
)
from tests.support.fakes.process import ProcessAnswer, ProcessCall, ProcessFake
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.roadmap_implement import (
    BRANCH,
    FAIL,
    PASS,
    PULL,
    RUNNING,
    branch_of,
    seed_staged,
)
from tests.support.roadmap_stage import STAGE_REPO

pytestmark = pytest.mark.usefixtures("keyring_store")

HEAD = "a" * 40
SECOND_PULL = 6


def _pull(
    api: GitHubApiFake,
    number: int = PULL,
    *,
    state: str = "open",
    draft: bool = True,
    merged: bool = False,
    head: str = HEAD,
    labels: tuple[str, ...] = (),
    branch: str = BRANCH,
) -> None:
    """GitHub's answer to the read of pull request `number`, whose head branch is `branch`."""
    payload = {
        "state": state,
        "draft": draft,
        "merged": merged,
        "head": {"sha": head, "ref": branch},
        "base": {"ref": "main"},
        "labels": [{"name": name} for name in labels],
    }
    api.route("GET", f"/repos/{STAGE_REPO}/pulls/{number}", github_json(payload))


def _checks(api: GitHubApiFake, *runs: dict[str, Any], head: str = HEAD) -> None:
    """GitHub's answer to the read of the check runs of commit `head`."""
    path = f"/repos/{STAGE_REPO}/commits/{head}/check-runs?per_page=100"
    api.route("GET", path, github_json({"total_count": len(runs), "check_runs": list(runs)}))


class _Ready:
    """The `gh pr ready` calls that the fake `gh` receives, and the pull requests it refuses."""

    def __init__(self, gh: ProcessFake) -> None:
        self.calls: list[tuple[str, ...]] = []
        self.refused: set[str] = set()
        gh.answer(lambda call: call.argv[1:3] == ("pr", "ready"), ProcessAnswer(side_effect=self))

    def __call__(self, call: ProcessCall) -> subprocess.CompletedProcess[str]:
        self.calls.append(call.argv[1:])
        code = 1 if call.argv[3] in self.refused else 0
        stderr = "GraphQL: Resource not accessible by integration" if code else ""
        return subprocess.CompletedProcess(call.argv, code, stdout="", stderr=stderr)


@pytest.fixture
def api(github_api_and_gh: tuple[GitHubApiFake, ProcessFake]) -> GitHubApiFake:
    return github_api_and_gh[0]


@pytest.fixture
def ready(github_api_and_gh: tuple[GitHubApiFake, ProcessFake]) -> _Ready:
    return _Ready(github_api_and_gh[1])


@pytest.fixture
def store() -> InMemoryRoadmapStore:
    return InMemoryRoadmapStore(repo=STAGE_REPO)


def _item(store: InMemoryRoadmapStore, number: int = 1) -> Item:
    item = store.item(number)
    assert item is not None
    return item


def _record(store: InMemoryRoadmapStore, number: int = 1) -> dict[str, str | None]:
    return {str(key): value for key, value in _item(store, number).job_record.items()}


def test_a_green_draft_is_marked_ready_once_and_recorded(
    store: InMemoryRoadmapStore, api: GitHubApiFake, ready: _Ready
) -> None:
    number = seed_staged(store)
    _pull(api)
    _checks(api, PASS, {**PASS, "name": "Lint"})

    applied = mark_stage_ready(store, repo=STAGE_REPO)

    assert (
        applied.marked,
        ready.calls,
        _record(store, number)[StageRecordKey.READY],
        _item(store, number).status,
    ) == ((number,), [("pr", "ready", str(PULL), "--repo", STAGE_REPO)], str(PULL), "Ready")


def test_a_green_draft_with_a_placeholder_group_title_is_refused_and_not_marked(
    store: InMemoryRoadmapStore, api: GitHubApiFake, ready: _Ready
) -> None:
    seed_staged(store)
    _pull(api)
    _checks(api, PASS)
    route_file(
        api,
        STAGE_REPO,
        "openspec/changes/1-the-job-drops-a-comment/tasks.md",
        HEAD,
        "## 1. x\n- [ ] 1.1 Do it\n",
    )

    applied = mark_stage_ready(store, repo=STAGE_REPO)

    assert applied.marked == ()
    assert ready.calls == []


def test_a_green_draft_with_the_open_finding_label_stays_a_draft_and_is_not_marked(
    store: InMemoryRoadmapStore, api: GitHubApiFake, ready: _Ready
) -> None:
    number = seed_staged(store)
    _pull(api, labels=(FIX_PLAN_LABEL,))
    _checks(api, PASS, {**PASS, "name": "Lint"})
    api.route(
        "POST",
        f"/repos/{STAGE_REPO}/issues/{PULL}/comments",
        github_json({"id": 1}, status=201),
    )

    applied = mark_stage_ready(store, repo=STAGE_REPO)
    second = mark_stage_ready(store, repo=STAGE_REPO)

    comments = [
        json.loads(sent.content)["body"]
        for sent in api.sent
        if sent.method == "POST" and sent.url.path.endswith(f"issues/{PULL}/comments")
    ]
    assert (
        applied.marked,
        applied.waiting,
        second.marked,
        len(comments),
        ready.calls,
        StageRecordKey.READY in _record(store, number),
        StageRecordKey.NEEDS_FIX in _record(store, number),
        FIX_PLAN_LABEL in comments[0],
    ) == ((), (number,), (), 1, [], False, True, True)


@pytest.mark.parametrize(
    "runs",
    [[PASS, FAIL], [PASS, RUNNING], [{**PASS, "conclusion": "cancelled"}], []],
    ids=["failed", "running", "cancelled", "no-check-run"],
)
def test_a_draft_with_a_check_that_did_not_pass_stays_a_draft_and_is_not_recorded(
    store: InMemoryRoadmapStore, api: GitHubApiFake, ready: _Ready, runs: list[dict[str, Any]]
) -> None:
    number = seed_staged(store)
    _pull(api)
    _checks(api, *runs)

    applied = mark_stage_ready(store, repo=STAGE_REPO)

    assert (
        applied.marked,
        applied.waiting,
        ready.calls,
        StageRecordKey.READY in _record(store, number),
    ) == ((), (number,), [], False)


def test_a_draft_that_no_item_records_is_never_read_or_marked(
    store: InMemoryRoadmapStore, api: GitHubApiFake, ready: _Ready
) -> None:
    store.seed_issue("fix(roadmap): a person's own work", labels=("type/bug",))
    _pull(api, 9)
    _checks(api, PASS)

    applied = mark_stage_ready(store, repo=STAGE_REPO)

    assert (applied.marked, api.requested, ready.calls) == ((), [], [])


def test_a_second_round_sends_no_request_for_a_pull_request_it_marked(
    store: InMemoryRoadmapStore, api: GitHubApiFake, ready: _Ready
) -> None:
    seed_staged(store)
    _pull(api)
    _checks(api, PASS)
    mark_stage_ready(store, repo=STAGE_REPO)
    sent = len(api.sent)

    second = mark_stage_ready(store, repo=STAGE_REPO)

    assert (second.marked, len(api.sent), len(ready.calls)) == ((), sent, 1)


@pytest.mark.parametrize(
    "state",
    [
        {"state": "open", "draft": False},
        {"state": "closed", "draft": True, "merged": False},
        {"state": "closed", "draft": False, "merged": True},
    ],
    ids=["ready", "closed", "merged"],
)
def test_a_pull_request_that_left_the_draft_state_is_recorded_and_not_marked(
    store: InMemoryRoadmapStore, api: GitHubApiFake, ready: _Ready, state: dict[str, Any]
) -> None:
    number = seed_staged(store)
    _pull(api, **state)
    _checks(api, PASS)

    applied = mark_stage_ready(store, repo=STAGE_REPO)
    again = mark_stage_ready(store, repo=STAGE_REPO)

    assert (
        applied.settled,
        again.settled,
        ready.calls,
        len(api.sent),
        _record(store, number)[StageRecordKey.READY],
    ) == ((number,), (), [], 1, str(PULL))


def test_a_round_with_no_recorded_draft_sends_no_request(
    store: InMemoryRoadmapStore, api: GitHubApiFake, ready: _Ready
) -> None:
    seed_staged(store, record=False)
    closed = seed_staged(store)
    store.close_by_hand(closed, CloseReason.COMPLETED)
    recorded = seed_staged(store, pull=SECOND_PULL)
    store.set_marks(_item(store, recorded), {StageRecordKey.READY: str(SECOND_PULL)})

    applied = mark_stage_ready(store, repo=STAGE_REPO)

    assert (applied.marked, api.requested, ready.calls, _item(store, closed).state) == (
        (),
        [],
        [],
        GitHubState.CLOSED,
    )


def test_a_draft_that_a_runner_job_works_on_stays_a_draft(
    store: InMemoryRoadmapStore, api: GitHubApiFake, ready: _Ready
) -> None:
    number = seed_staged(store)
    store.set_marks(_item(store, number), {ImplementRecordKey.JOB: "devops-cli-runner-1"})
    _pull(api)
    _checks(api, PASS)

    applied = mark_stage_ready(store, repo=STAGE_REPO)

    assert (applied.marked, api.requested, ready.calls) == ((), [], [])


def test_one_refused_pull_request_does_not_stop_the_next_and_fails_the_round_naming_it(
    store: InMemoryRoadmapStore, api: GitHubApiFake, ready: _Ready
) -> None:
    first = seed_staged(store)
    second = seed_staged(store, pull=SECOND_PULL)
    for item, number in ((first, PULL), (second, SECOND_PULL)):
        _pull(api, number, head=str(number) * 40, branch=branch_of(item))
        _checks(api, PASS, head=str(number) * 40)
    ready.refused.add(str(PULL))

    with pytest.raises(RoadmapStageError) as raised:
        mark_stage_ready(store, repo=STAGE_REPO)

    assert (
        raised.value.failed_items,
        f"#{first}" in str(raised.value),
        [call[2] for call in ready.calls],
        _record(store, second)[StageRecordKey.READY],
        StageRecordKey.READY in _record(store, first),
    ) == ((first,), True, [str(PULL), str(SECOND_PULL)], str(SECOND_PULL), False)


def test_a_pull_request_that_github_cannot_find_fails_its_item_and_is_read_again(
    store: InMemoryRoadmapStore, api: GitHubApiFake, ready: _Ready
) -> None:
    """GitHub also answers 404 for a repository the token cannot see, so the answer is no proof
    that the pull request is gone: the row records nothing and the next round reads it again."""
    number = seed_staged(store)

    with pytest.raises(RoadmapStageError) as raised:
        mark_stage_ready(store, repo=STAGE_REPO)
    sent = len(api.sent)
    with pytest.raises(RoadmapStageError) as again:
        mark_stage_ready(store, repo=STAGE_REPO)

    assert (
        raised.value.failed_items,
        again.value.failed_items,
        StageRecordKey.READY in _record(store, number),
        ready.calls,
        len(api.sent) > sent,
    ) == ((number,), (number,), False, [], True)


def test_a_rate_limit_stops_the_round_at_the_first_pull_request(
    store: InMemoryRoadmapStore,
    api: GitHubApiFake,
    ready: _Ready,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Every later read would be refused too, and each would spend the budget of the Service."""
    for pull in (PULL, SECOND_PULL, SECOND_PULL + 1):
        seed_staged(store, pull=pull)
    read: list[int] = []

    def refuse(self: GitHubClient, repo: str, number: int) -> None:
        read.append(number)
        raise GitHubRateLimitError("No requests are left.", operation="roadmap.read")

    monkeypatch.setattr(GitHubClient, "get_pull_status", refuse)

    with pytest.raises(GitHubRateLimitError, match="No requests are left"):
        mark_stage_ready(store, repo=STAGE_REPO)

    assert (read, ready.calls) == ([PULL], [])


def test_a_head_that_moved_after_the_checks_stays_a_draft_and_is_read_again(
    store: InMemoryRoadmapStore, api: GitHubApiFake, ready: _Ready
) -> None:
    """A push after the read of the checks is a head that no check judged."""
    number = seed_staged(store)
    opened = {"state": "open", "draft": True, "merged": False}
    api.route(
        "GET",
        f"/repos/{STAGE_REPO}/pulls/{PULL}",
        github_json({**opened, "head": {"sha": HEAD, "ref": BRANCH}}),
        github_json({**opened, "head": {"sha": "b" * 40, "ref": BRANCH}}),
    )
    _checks(api, PASS)

    applied = mark_stage_ready(store, repo=STAGE_REPO)

    assert (
        applied.marked,
        applied.waiting,
        ready.calls,
        StageRecordKey.READY in _record(store, number),
    ) == (
        (),
        (number,),
        [],
        False,
    )


def test_the_round_never_calls_the_commit_status_endpoint(
    store: InMemoryRoadmapStore, api: GitHubApiFake, ready: _Ready
) -> None:
    seed_staged(store)
    _pull(api)
    _checks(api, PASS)

    mark_stage_ready(store, repo=STAGE_REPO)

    assert [url for url in api.requested if "/status" in url] == []


def test_the_decision_of_one_function_rules_the_round(
    store: InMemoryRoadmapStore,
    api: GitHubApiFake,
    ready: _Ready,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seed_staged(store)
    _pull(api)
    _checks(api, PASS)
    monkeypatch.setattr(
        stage_ready, "draft_readiness", lambda _draft: Readiness(Answer.REFUSE, "refused")
    )

    applied = mark_stage_ready(store, repo=STAGE_REPO)

    assert (applied.marked, ready.calls) == ((), [])


WATCH_ROW = next(row for row in STATUS_LANE_ROWS if row.name == "watch")


def test_the_row_follows_implement_on_the_status_lane_needs_no_clone_and_is_due_every_three_minutes() -> (
    None
):
    """The row calls no model, so a long model-lane round never delays it."""
    assert (
        [row.name for row in STATUS_LANE_ROWS],
        "watch" in [row.name for row in MODEL_LANE_ROWS],
        WATCH_ROW.needs_clone,
        WATCH_ROW.first_run_due,
        WATCH_ROW.interval,
    ) == (
        [
            "metrics",
            "implement",
            "plan_drift",
            "watch",
            "stage",
            "cleanup",
            "open",
            "release_comments",
            "redeliver",
            "onboard",
            "incident",
            "github_status",
            "cloudflare_status",
        ],
        False,
        False,
        True,
        timedelta(minutes=3),
    )


@pytest.mark.usefixtures("cluster")
def test_a_round_of_the_row_marks_the_green_draft_ready(
    store: InMemoryRoadmapStore, api: GitHubApiFake, ready: _Ready
) -> None:
    seed_staged(store)
    _pull(api)
    _checks(api, PASS)
    changed = {
        "filename": "openspec/changes/1-the-job-drops-a-comment/proposal.md",
        "status": "added",
    }
    route_compare_files(api, STAGE_REPO, "main", HEAD, changed, merge_base="b" * 40)

    outcome = WATCH_ROW.runner(store=store, repo=STAGE_REPO)

    assert (outcome, ready.calls) == (
        JobOutcome(),
        [("pr", "ready", str(PULL), "--repo", STAGE_REPO)],
    )


def test_a_finished_runner_job_does_not_hold_back_a_green_draft(
    store: InMemoryRoadmapStore, api: GitHubApiFake, ready: _Ready
) -> None:
    """stage_ready ignores a finished implement.job when implement.job_state is set (#5251)."""
    number = seed_staged(store)
    store.set_marks(
        _item(store, number),
        {
            ImplementRecordKey.JOB: "devops-cli-runner-1",
            ImplementRecordKey.JOB_STATE: "failed",
        },
    )
    _pull(api)
    _checks(api, PASS)

    applied = mark_stage_ready(store, repo=STAGE_REPO)

    assert applied.marked == (number,)


@pytest.mark.parametrize(
    ("state", "merged"), [("open", False), ("closed", True)], ids=["green-draft", "merged"]
)
def test_a_pull_request_whose_head_branch_is_not_the_recorded_branch_is_not_the_plan_of_the_item(
    store: InMemoryRoadmapStore, api: GitHubApiFake, ready: _Ready, state: str, merged: bool
) -> None:
    """The record names the pull request by its number, and its head branch is not `stage.branch`
    (#7347): the round marks nothing ready and sends no record write."""
    seed_staged(store)
    payload = {
        "state": state,
        "draft": state == "open",
        "merged": merged,
        "head": {"sha": HEAD, "ref": "feat/4107-add-the-rows"},
        "base": {"ref": "main"},
        "labels": [],
    }
    api.route("GET", f"/repos/{STAGE_REPO}/pulls/{PULL}", github_json(payload))
    _checks(api, PASS)
    writes = len(store.job_writes())

    applied = mark_stage_ready(store, repo=STAGE_REPO)

    assert (applied.marked, applied.settled, ready.calls, store.job_writes()[writes:]) == (
        (),
        (),
        [],
        [],
    )
