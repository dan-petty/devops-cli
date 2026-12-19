"""`devops roadmap stage`: a staged branch whose item closed loses its draft and its branch when
only the App wrote to it (#2654)."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from devops_cli.roadmap.stage.stage import StagePlan, parse_filters
from devops_cli.roadmap.stores.store import GitHubState, ItemField, StageRecordKey
from tests.support.fakes.github import API, github_json
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.roadmap_stage import STAGE_NAME, STAGE_REPO, StageRepo, apply_stage, stage_plan

if TYPE_CHECKING:
    from tests.support.fakes.github import GitHubApiFake

pytestmark = [pytest.mark.usefixtures("keyring_store"), pytest.mark.live("git")]

BRANCH = "fix/1-the-job-drops-a-comment"
PULL = 2
"""The draft pull request of issue #1, which the store opens as its second issue."""
CLOSE = f"PATCH {API}/repos/{STAGE_REPO}/pulls/{PULL}"


@pytest.fixture(autouse=True)
def closed_pull(github_api: GitHubApiFake) -> GitHubApiFake:
    github_api.route("PATCH", f"/repos/{STAGE_REPO}/pulls/{PULL}", github_json({"number": PULL}))
    return github_api


def _staged_item(
    state: GitHubState = GitHubState.CLOSED, *, branch: str = BRANCH
) -> InMemoryRoadmapStore:
    """A store whose issue #1 holds the record of a staged branch and of its open draft, the
    pull request `PULL` on that branch."""
    store = InMemoryRoadmapStore(repo=STAGE_REPO)
    number = store.seed_issue(
        "fix(roadmap): the job drops a comment",
        state=state,
        fields={ItemField.STATUS: "Ready", ItemField.PRIORITY: "P1-High"},
    )
    pull = store.seed_pull("docs(spec): plan #1 the job drops a comment", head_ref=branch)
    item = store.item(number)
    assert item is not None
    store.set_marks(
        item,
        {
            StageRecordKey.BRANCH: branch,
            StageRecordKey.PR: str(pull),
            StageRecordKey.SHA: "abc",
        },
    )
    return store


def _plan(store: InMemoryRoadmapStore, repo: StageRepo) -> StagePlan:
    """The plan of a round whose filter names no item to stage: the item has no `type/bug` label,
    so only the reconcile of the staged branches runs."""
    return stage_plan(
        store,
        repo=STAGE_REPO,
        source=repo.clone,
        filters=parse_filters(("status=ready", "type=bug")),
        item_number=None,
    )


def _record(store: InMemoryRoadmapStore) -> dict[str, str | None]:
    item = store.item(1)
    assert item is not None
    return {
        key.value: value
        for key, value in item.job_record.items()
        if "." in key.value and value is not None
    }


def _branches(repo: StageRepo) -> list[str]:
    return repo.origin_git("branch", "--format=%(refname:short)").split()


def test_a_closed_item_loses_a_branch_that_only_the_app_wrote_to(
    stage_repo: StageRepo, closed_pull: GitHubApiFake
) -> None:
    stage_repo.push_branch(BRANCH, author=STAGE_NAME)
    store = _staged_item()

    plan = _plan(store, stage_repo)
    applied = apply_stage(store, plan, source=stage_repo.clone)

    assert [(r.number, r.branch, r.pull) for r in plan.removals] == [(1, BRANCH, PULL)]
    assert applied.removed == (1,)
    assert _branches(stage_repo) == ["main"]
    assert closed_pull.requested == [CLOSE]
    assert json.loads(closed_pull.sent[0].content) == {"state": "closed"}
    assert _record(store) == {}


def test_a_closed_item_loses_a_branch_whose_other_commit_is_a_clean_merge_by_a_person(
    stage_repo: StageRepo, closed_pull: GitHubApiFake
) -> None:
    stage_repo.push_branch(BRANCH, author=STAGE_NAME)
    stage_repo.push_merge(BRANCH, author="Person")
    store = _staged_item()

    plan = _plan(store, stage_repo)
    applied = apply_stage(store, plan, source=stage_repo.clone)

    assert [(r.number, r.branch, r.pull) for r in plan.removals] == [(1, BRANCH, PULL)]
    assert applied.removed == (1,)
    assert _branches(stage_repo) == ["main"]
    assert closed_pull.requested == [CLOSE]


def test_a_closed_item_keeps_a_branch_that_holds_a_commit_of_another_author(
    stage_repo: StageRepo, closed_pull: GitHubApiFake
) -> None:
    stage_repo.push_branch(BRANCH, author=STAGE_NAME)
    stage_repo.push_branch(BRANCH, author="Person")
    store = _staged_item()

    plan = _plan(store, stage_repo)
    applied = apply_stage(store, plan, source=stage_repo.clone)

    assert plan.removals == ()
    assert [(k.number, k.branch) for k in plan.kept] == [(1, BRANCH)]
    assert "commit(s) by another author" in plan.kept[0].reason
    assert applied.removed == ()
    assert BRANCH in _branches(stage_repo)
    assert closed_pull.requested == []
    assert _record(store)["stage.branch"] == BRANCH


def test_a_closed_item_whose_branch_is_gone_loses_its_record_and_costs_no_request(
    stage_repo: StageRepo, closed_pull: GitHubApiFake
) -> None:
    store = _staged_item()

    plan = _plan(store, stage_repo)
    apply_stage(store, plan, source=stage_repo.clone)

    assert [(r.number, r.gone) for r in plan.removals] == [(1, True)]
    assert closed_pull.requested == []
    assert _record(store) == {}


def test_an_open_item_keeps_its_staged_branch(
    stage_repo: StageRepo, closed_pull: GitHubApiFake
) -> None:
    stage_repo.push_branch(BRANCH, author=STAGE_NAME)
    store = _staged_item(GitHubState.OPEN)

    closed_pull.route(
        "GET",
        f"/repos/{STAGE_REPO}/pulls/{PULL}",
        github_json(
            {"state": "open", "draft": True, "merged": False, "head": {"sha": "abc", "ref": BRANCH}}
        ),
    )

    plan = _plan(store, stage_repo)
    apply_stage(store, plan, source=stage_repo.clone)

    assert (plan.removals, plan.kept) == ((), ())
    assert BRANCH in _branches(stage_repo)
    assert closed_pull.requested == [f"GET {API}/repos/{STAGE_REPO}/pulls/{PULL}"]
