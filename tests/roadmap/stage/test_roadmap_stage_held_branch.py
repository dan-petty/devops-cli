"""A pushed branch holds its item, and the held check reads no plan (#8039).

The stage selection leaves out an item while `origin` holds its branch. It reads the branches of
`origin` and no pull request, no change file and no plan: a draft plan that fails a check is
repaired by `fix-checks`, and the job never stages that item again.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from devops_cli.roadmap.stage.stage import StageAttempt, parse_filters, read_stage_selection
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.roadmap_stage import STAGE_REPO, StageRepo, seed_stageable

if TYPE_CHECKING:
    from tests.support.fakes.github import GitHubApiFake

pytestmark = [pytest.mark.usefixtures("keyring_store"), pytest.mark.live("git")]

BRANCH = "fix/1-the-job-drops-a-comment"


def test_a_branch_of_origin_holds_the_item_and_the_selection_reads_no_plan_and_no_pull_request(
    stage_repo: StageRepo, github_api: GitHubApiFake
) -> None:
    store = InMemoryRoadmapStore(repo=STAGE_REPO)
    number = seed_stageable(store)
    stage_repo.push_branch(BRANCH, author="Person")

    selection = read_stage_selection(
        store,
        repo=STAGE_REPO,
        source=stage_repo.clone,
        filters=parse_filters(("status=ready",)),
        limit=3,
        planned_limit=20,
    ).selection

    assert selection.selected == ()
    (left,) = selection.left_out
    assert (left.number, left.reason) == (
        number,
        f"Issue {number} is held by a pushed branch: origin/{BRANCH}.",
    )
    assert github_api.requested == []


def test_the_counts_of_an_attempt_hold_no_gate_and_no_verification_round() -> None:
    assert StageAttempt(1, plan_calls=1, tokens=5, seconds=2).counts() == {
        "plan_calls": 1,
        "tokens": 5,
        "seconds": 2,
    }
    assert StageAttempt(1, plan_calls=None).counts() == {"tokens": 0, "seconds": 0}


def test_the_usage_of_an_attempt_reaches_its_counts_and_names_when_the_run_gave_it() -> None:
    attempt = StageAttempt(
        1,
        plan_calls=1,
        tokens=5,
        seconds=2,
        cost_usd_micros=1200,
        models=1,
        input_tokens_p50=40,
        input_tokens_max=40,
        model="served-model",
        route="gateway/route",
    )

    assert attempt.counts() == {
        "plan_calls": 1,
        "tokens": 5,
        "seconds": 2,
        "cost_usd_micros": 1200,
        "models": 1,
        "input_tokens_p50": 40,
        "input_tokens_max": 40,
    }
    assert attempt.names() == {"model": "served-model", "route": "gateway/route"}


def test_an_attempt_with_no_usage_gets_no_invented_zero() -> None:
    attempt = StageAttempt(1, plan_calls=None)

    assert "cost_usd_micros" not in attempt.counts()
    assert attempt.names() == {}
