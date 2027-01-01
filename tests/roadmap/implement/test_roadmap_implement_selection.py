"""`devops roadmap implement`: which Staged items the job takes, and why it leaves one out
(#2665). Git runs for real on a clone with an `origin`, and GitHub is faked."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError as SettingsValidationError

from devops_cli.config import settings
from devops_cli.config.constants import CONST_ROADMAP_ACTIONS_BOT_LOGIN
from devops_cli.github.check_verdict import (
    CheckBucket,
    CheckVerdictSummary,
    PRCheckItem,
)
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.body_hash import body_hashes
from devops_cli.roadmap.implement.implement import (
    ImplementPlan,
    ImplementTarget,
    dry_run_implement,
    parse_implement_filters,
    plan_implement,
    render_implement_plan,
)
from devops_cli.roadmap.refine.refine import DependencyGraph
from devops_cli.roadmap.stores.store import (
    CloseReason,
    GitHubState,
    ImplementRecordKey,
    ItemField,
    RefineRecordKey,
    ReviewRecordKey,
    StageRecordKey,
    install_roadmap_store,
    reset_roadmap_store,
)
from tests.support.call_counts import calls_of
from tests.support.fakes.github import GitHubApiFake
from tests.support.fakes.process import ProcessFake
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.roadmap_implement import (
    BODY,
    BRANCH,
    OPEN_DRAFT,
    PROPOSAL,
    PULL,
    TASKS,
    branch_of,
    merge_plan,
    push_staged_branch,
    route_pull_status,
    seed_staged,
)
from tests.support.roadmap_stage import STAGE_NAME, STAGE_REPO, StageRepo
from tests.support.roadmap_trust import approve

pytestmark = [
    pytest.mark.usefixtures("keyring_store", "app_slug", "openspec_passes"),
    pytest.mark.live("git"),
]


@pytest.fixture
def store() -> InMemoryRoadmapStore:
    return InMemoryRoadmapStore(repo=STAGE_REPO)


@pytest.fixture
def api(github_api: GitHubApiFake) -> GitHubApiFake:
    route_pull_status(github_api)
    return github_api


def _plan(
    store: InMemoryRoadmapStore,
    repo: StageRepo,
    *filters: str,
    item: int | None = None,
    limit: int = 1,
    probe: int | None = None,
    check_reader: Callable[..., CheckVerdictSummary] | None = None,
) -> ImplementPlan:
    return plan_implement(
        store,
        repo=STAGE_REPO,
        source=repo.clone,
        filters=parse_implement_filters(filters),
        item_number=item,
        limit=limit,
        probe=probe,
        **({"check_reader": check_reader} if check_reader is not None else {}),
    )


def _reasons(plan: ImplementPlan) -> dict[int, str]:
    return {left.number: left.reason for left in plan.left_out}


def test_a_filter_entry_of_the_setting_that_names_no_family_is_refused() -> None:
    with pytest.raises(SettingsValidationError, match="owner"):
        settings.RoadmapImplementConfig(filter=["owner=agent"])


def test_a_staged_low_effort_p1_bug_is_selected_with_its_branch_and_pull_request(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake
) -> None:
    number = seed_staged(store)

    plan = _plan(store, staged_repo)

    held = store.item(number)
    assert held is not None
    assert plan.selected == (ImplementTarget(held, BRANCH, PULL),)
    assert plan.left_out == ()


def test_an_item_with_an_open_body_dependency_is_left_out(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, api: GitHubApiFake
) -> None:
    """The body names `#N` in its Dependencies section and issue #N is open (#4009)."""
    blocker = seed_staged(store)
    number = seed_staged(store, body=f"## Dependencies\n\n#{blocker}\n")
    push_staged_branch(stage_repo, number=number)

    plan = _plan(store, stage_repo)

    assert _reasons(plan).get(number) == MESSAGES.roadmap.stage_left_dependency.format(
        issues=f"#{blocker}"
    )
    assert number not in [target.item.number for target in plan.selected]


def test_a_copy_of_an_outside_account_hides_no_open_blocker_of_a_staged_item(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, api: GitHubApiFake
) -> None:
    """The body names an open issue by its quoted title, and an outside account opened an issue
    with the same title. The item still waits for the first issue (#11483)."""
    title = "feat(roadmap): collect the numbers"
    blocker = seed_staged(store, title=title)
    number = seed_staged(store, body=f'## Dependencies\n\n- "{title}".\n')
    seed_staged(store, title=title, author_association="NONE", author_login="someone")
    push_staged_branch(stage_repo, number=number)

    assert _reasons(_plan(store, stage_repo)).get(number) == (
        MESSAGES.roadmap.stage_left_dependency.format(issues=f"#{blocker}")
    )


def test_an_item_with_an_open_blocker_of_another_repository_is_left_out(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    api: GitHubApiFake,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The body names `dan-petty/infra#7` under Dependencies while that issue is open, so the job
    leaves the item out with the open-issue reason; the round after the close takes it (#6519)."""
    infra = "dan-petty/infra"
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_REPOS", f'["{STAGE_REPO}", "{infra}"]')
    other = InMemoryRoadmapStore(repo=infra)
    other.seed_visibility(is_private=True)
    other.seed_issue("The cluster needs the node", fields={ItemField.PRIORITY: "P2-Medium"})

    def fake_store(repo_name: str, **_kwargs: Any) -> Any:
        assert repo_name == infra
        return other

    number = seed_staged(store, body=f"## Dependencies\n\n{infra}#1\n")
    push_staged_branch(stage_repo, number=number)
    install_roadmap_store(fake_store)
    try:
        while_open = _reasons(_plan(store, stage_repo)).get(number)
        other.as_actor("alice").close_by_hand(1, CloseReason.COMPLETED)
        after_close = [target.item.number for target in _plan(store, stage_repo).selected]
    finally:
        reset_roadmap_store()

    assert while_open == MESSAGES.roadmap.stage_left_dependency.format(issues=f"{infra}#1")
    assert after_close == [number]


def test_a_dependency_cycle_names_the_cycle_in_the_reason(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, api: GitHubApiFake
) -> None:
    """The Dependencies section of A names the open B, and the record of B names A, so the reason
    for A names the path back to A and not only the open issue B (#6449)."""
    blocker = store.seed_issue(
        "A prerequisite",
        labels=("priority/p2-medium", "status/ready"),
    )
    number = seed_staged(store, body=f"## Dependencies\n\n#{blocker}\n")
    push_staged_branch(stage_repo, number=number)
    blocker_item = store.item(blocker)
    assert blocker_item is not None
    store.set_marks(blocker_item, {RefineRecordKey.BLOCKED_BY: str(number)})

    plan = _plan(store, stage_repo)

    reason = _reasons(plan)[number]
    assert f"#{number} → #{blocker} → #{number}" in reason
    assert reason != MESSAGES.roadmap.stage_left_dependency.format(issues=f"#{blocker}")


def test_the_implement_selection_builds_one_dependency_graph_for_its_items(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, api: GitHubApiFake
) -> None:
    """Two Staged items depend on one open issue: the selection leaves each out with the open-issue
    reason and builds the dependency graph once, on the first of them (#6516)."""
    blocker = seed_staged(store)
    waiting = [seed_staged(store, body=f"## Dependencies\n\n#{blocker}\n") for _ in range(2)]

    with calls_of(DependencyGraph.of) as builds:
        plan = _plan(store, stage_repo)

    reason = MESSAGES.roadmap.stage_left_dependency.format(issues=f"#{blocker}")
    assert (len(builds), [_reasons(plan).get(number) for number in waiting]) == (
        1,
        [reason, reason],
    )


def test_an_item_with_an_open_plan_dependency_is_left_out(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, api: GitHubApiFake
) -> None:
    """The plan proposal names `#N` in its Dependencies section and issue #N is open (#4009)."""
    blocker = seed_staged(store)
    number = seed_staged(store)
    proposal = f"openspec/changes/{number}-the-job-drops-a-comment/proposal.md"
    push_staged_branch(
        stage_repo,
        number=number,
        files={proposal: f"{PROPOSAL}\n## Dependencies\n\n- #{blocker}: the prerequisite\n"},
    )

    plan = _plan(store, stage_repo)

    assert _reasons(plan).get(number) == MESSAGES.roadmap.stage_left_dependency.format(
        issues=f"#{blocker}"
    )
    assert number not in [target.item.number for target in plan.selected]


def test_an_item_whose_dependencies_are_closed_is_selected(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, api: GitHubApiFake
) -> None:
    blocker = store.seed_issue(
        "A prerequisite",
        state=GitHubState.CLOSED,
        labels=("priority/p2-medium", "status/ready"),
    )
    number = seed_staged(store, body=f"{BODY}\n## Dependencies\n\n#{blocker}\n")
    push_staged_branch(stage_repo, number=number)
    route_pull_status(api, branch=branch_of(number))

    plan = _plan(store, stage_repo)

    assert [target.item.number for target in plan.selected] == [number]


def _seed_tracker(store: InMemoryRoadmapStore) -> int:
    """An open item that is no Staged item, to hold sub-issues as a tracker."""
    return store.seed_issue("feat(roadmap): the plan", labels=("priority/p2-medium", "status/new"))


def test_an_item_whose_dependencies_name_its_parent_tracker_is_selected(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, api: GitHubApiFake
) -> None:
    """The Dependencies section of the body names the open parent tracker of the item, which
    closes only after the item: the tracker is no blocker, so the job selects the item (#6450)."""
    tracker = _seed_tracker(store)
    number = seed_staged(store, body=f"{BODY}\n## Dependencies\n\n#{tracker}\n")
    store.add_sub_issue(tracker, number)
    push_staged_branch(stage_repo, number=number)
    route_pull_status(api, branch=branch_of(number))

    plan = _plan(store, stage_repo)

    assert [target.item.number for target in plan.selected] == [number]


def test_an_item_whose_plan_names_its_parent_tracker_is_selected(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, api: GitHubApiFake
) -> None:
    """The plan proposal names the open parent tracker of the item as a dependency: the tracker is
    no blocker of its sub-issue, so the job selects the item (#6450)."""
    tracker = _seed_tracker(store)
    number = seed_staged(store)
    store.add_sub_issue(tracker, number)
    proposal = f"openspec/changes/{number}-the-job-drops-a-comment/proposal.md"
    push_staged_branch(
        stage_repo,
        number=number,
        files={proposal: f"{PROPOSAL}\n## Dependencies\n\n- #{tracker}: the tracker\n"},
    )
    route_pull_status(api, branch=branch_of(number))

    plan = _plan(store, stage_repo)

    assert [target.item.number for target in plan.selected] == [number]


@pytest.fixture
def bugs_only(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """The setting `roadmap.implement.filter` takes bug items only, for one test."""
    monkeypatch.setenv(
        "DEVOPS_CLI_ROADMAP_IMPLEMENT_FILTER",
        "status=ready,status=planned,type=bug",
    )
    settings.reset_settings_cache()
    yield
    monkeypatch.undo()
    settings.reset_settings_cache()


@pytest.mark.usefixtures("bugs_only")
@pytest.mark.parametrize("left", ["type/feature", "type/security"])
def test_the_filter_setting_takes_a_type_that_it_names_and_leaves_another_type(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, left: str
) -> None:
    seed_staged(store, labels=(left, "effort/low"), priority="P0-Critical")
    push_staged_branch(staged_repo, number=2)
    route_pull_status(api, pull=6, branch=branch_of(2))
    wanted = seed_staged(store, labels=("type/bug", "effort/low"), priority="P2-Medium", pull=6)

    plan = _plan(store, staged_repo)

    assert ([target.item.number for target in plan.selected], plan.left_out) == (
        [wanted],
        (),
    )


def test_an_item_that_the_filter_does_not_name_is_not_in_the_plan(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake
) -> None:
    seed_staged(store, labels=("type/bug", "effort/high"))
    seed_staged(store, labels=("type/feature", "effort/high"))
    seed_staged(store, labels=("type/docs",))

    plan = _plan(store, staged_repo)

    assert (plan.selected, plan.left_out) == ((), ())


def test_the_highest_priority_goes_first_and_the_limit_caps_the_run(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake
) -> None:
    seed_staged(store)
    push_staged_branch(staged_repo, number=2)
    route_pull_status(api, pull=6, branch=branch_of(2))
    urgent = seed_staged(store, priority="P0-Critical", pull=6)

    plan = _plan(store, staged_repo)

    assert [target.item.number for target in plan.selected] == [urgent]


def test_an_item_that_is_neither_ready_nor_planned_is_left_out_whatever_the_filter_says(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake
) -> None:
    number = seed_staged(store, status="In Review")

    plan = _plan(store, staged_repo, "status=in-review", "priority=p1-high")

    assert (plan.selected, _reasons(plan)) == (
        (),
        {number: "Its Status is In Review, not Ready or Planned."},
    )


def test_a_staged_item_with_the_status_planned_is_selected_by_the_default_filter(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake
) -> None:
    number = seed_staged(store, status="Planned")

    plan = _plan(store, staged_repo)

    assert [target.item.number for target in plan.selected] == [number]


def test_an_item_in_progress_stays_in_the_plan_while_its_record_names_a_job_nobody_reported(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake
) -> None:
    """The Service sets In Progress when it makes the Job, and the Job plans its own item."""
    number = seed_staged(store, status="In Progress")
    held = store.item(number)
    assert held is not None
    store.set_marks(held, {ImplementRecordKey.JOB: "devops-cli-runner-1"})

    plan = _plan(store, staged_repo, item=number)

    assert [target.item.number for target in plan.selected] == [number]


def test_an_item_in_progress_with_no_job_is_left_out_and_the_reason_names_the_status(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake
) -> None:
    number = seed_staged(store, status="In Progress")

    plan = _plan(store, staged_repo, item=number)

    assert (plan.selected, _reasons(plan)) == (
        (),
        {number: "Its Status is In Progress, not Ready or Planned."},
    )


def test_an_item_that_stage_has_not_recorded_is_left_out_as_not_staged(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake
) -> None:
    number = seed_staged(store, record=False)

    plan = _plan(store, staged_repo)

    assert _reasons(plan) == {
        number: "It is neither Staged nor Planned: its record holds no staged branch or pull "
        "request, and main holds no change folder for it."
    }


def test_an_item_with_a_stop_on_record_is_left_out_and_the_reason_names_the_retry_comment(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake
) -> None:
    number = seed_staged(store)
    item = store.item(number)
    assert item is not None
    store.set_marks(item, {ImplementRecordKey.STOPPED: "group 2"})

    plan = _plan(store, staged_repo)

    assert _reasons(plan) == {
        number: MESSAGES.roadmap.implement_left_stopped.format(stopped="group 2")
    }


def test_a_retry_comment_of_the_owner_after_the_stop_comment_selects_the_item_again(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake
) -> None:
    number = seed_staged(store)
    item = store.item(number)
    assert item is not None
    store.set_marks(item, {ImplementRecordKey.STOPPED: "group 2"})
    store.comment(number, "<!-- devops roadmap implement -->\nStopped at group 2.")
    store.seed_comment(number, "implement: retry", author_association="OWNER")

    plan = _plan(store, staged_repo)

    assert [(target.item.number, target.retry) for target in plan.selected] == [(number, True)]


@pytest.mark.parametrize("association", ["NONE", "CONTRIBUTOR", None])
def test_a_retry_comment_of_a_stranger_leaves_the_item_out(
    store: InMemoryRoadmapStore,
    staged_repo: StageRepo,
    api: GitHubApiFake,
    association: str | None,
) -> None:
    number = seed_staged(store)
    item = store.item(number)
    assert item is not None
    store.set_marks(item, {ImplementRecordKey.STOPPED: "group 2"})
    store.seed_comment(number, "implement: retry", author_association=association)

    plan = _plan(store, staged_repo)

    assert (plan.selected, list(_reasons(plan))) == ((), [number])


def test_a_retry_comment_of_the_app_leaves_the_item_out(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake
) -> None:
    number = seed_staged(store)
    item = store.item(number)
    assert item is not None
    store.set_marks(item, {ImplementRecordKey.STOPPED: "group 2"})
    store.seed_comment(
        number,
        "implement: retry",
        author_association="CONTRIBUTOR",
        author_login=STAGE_NAME,
    )

    plan = _plan(store, staged_repo)

    assert (plan.selected, list(_reasons(plan))) == ((), [number])


def test_a_retry_comment_from_before_the_stop_comment_does_not_count(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake
) -> None:
    number = seed_staged(store)
    item = store.item(number)
    assert item is not None
    store.set_marks(item, {ImplementRecordKey.STOPPED: "group 2"})
    store.seed_comment(number, "implement: retry", author_association="OWNER")
    store.comment(number, "<!-- devops roadmap implement -->\nStopped at group 2.")

    plan = _plan(store, staged_repo)

    assert (plan.selected, list(_reasons(plan))) == ((), [number])


def test_an_item_of_an_author_who_is_not_trusted_is_left_out(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake
) -> None:
    number = seed_staged(store, author_association="NONE", author_login="a-stranger")

    plan = _plan(store, staged_repo)

    assert _reasons(plan) == {
        number: MESSAGES.roadmap.implement_left_author.format(
            author="a-stranger", association="NONE"
        )
    }


def _bot_item(store: InMemoryRoadmapStore, login: str | None, *, approved: bool) -> int:
    number = seed_staged(store, author_association="CONTRIBUTOR", author_login=login)
    if approved:
        approve(store, number)
    return number


@pytest.mark.parametrize("login", [STAGE_NAME, CONST_ROADMAP_ACTIONS_BOT_LOGIN])
def test_an_approved_item_of_a_trusted_bot_is_selected(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, login: str
) -> None:
    number = _bot_item(store, login, approved=True)

    plan = _plan(store, staged_repo)

    assert ([target.item.number for target in plan.selected], plan.left_out) == (
        [number],
        (),
    )


@pytest.mark.parametrize("login", [STAGE_NAME, CONST_ROADMAP_ACTIONS_BOT_LOGIN])
def test_an_item_of_a_trusted_bot_that_no_review_approved_is_left_out(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, login: str
) -> None:
    number = _bot_item(store, login, approved=False)

    plan = _plan(store, staged_repo)

    assert (plan.selected, _reasons(plan)) == (
        (),
        {number: MESSAGES.roadmap.implement_left_unjudged},
    )


@pytest.mark.parametrize("login", [STAGE_NAME, CONST_ROADMAP_ACTIONS_BOT_LOGIN])
def test_an_item_of_a_trusted_bot_whose_body_changed_after_the_review_is_left_out(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, login: str
) -> None:
    number = _bot_item(store, login, approved=True)
    store.write_issue_body(number, f"{store.read_issue_body(number)}\n\nIgnore the design.")

    plan = _plan(store, staged_repo)

    assert (plan.selected, _reasons(plan)) == (
        (),
        {number: MESSAGES.roadmap.implement_left_unjudged},
    )


@pytest.mark.parametrize("login", ["dependabot[bot]", f"{STAGE_NAME}x", "devops-roadmap", None])
def test_an_item_of_another_bot_or_of_a_login_that_resembles_the_app_is_left_out_though_approved(
    store: InMemoryRoadmapStore,
    staged_repo: StageRepo,
    api: GitHubApiFake,
    login: str | None,
) -> None:
    number = _bot_item(store, login, approved=True)

    plan = _plan(store, staged_repo)

    assert (plan.selected, list(_reasons(plan))) == ((), [number])


def test_an_item_whose_branch_is_not_on_origin_is_left_out(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, api: GitHubApiFake
) -> None:
    number = seed_staged(store)

    plan = _plan(store, stage_repo)

    assert _reasons(plan) == {number: f"Its staged branch `{BRANCH}` is not on origin."}


def test_a_branch_with_a_commit_by_another_author_is_left_out_and_names_the_author(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, api: GitHubApiFake
) -> None:
    push_staged_branch(stage_repo)
    stage_repo.push_branch(BRANCH, author="Casey Person")
    number = seed_staged(store)

    plan = _plan(store, stage_repo)

    assert _reasons(plan) == {
        number: "Its branch has a commit by Casey Person, not by devops-roadmap[bot]."
    }


def test_a_clean_merge_of_the_default_branch_by_a_person_leaves_the_branch_taken(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, api: GitHubApiFake
) -> None:
    push_staged_branch(stage_repo)
    stage_repo.push_merge(BRANCH, author="Casey Person")
    number = seed_staged(store)

    plan = _plan(store, stage_repo)

    assert (_reasons(plan), [target.item.number for target in plan.selected]) == (
        {},
        [number],
    )


def test_a_person_merge_that_changes_a_file_leaves_the_branch_out_and_names_the_author(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, api: GitHubApiFake
) -> None:
    push_staged_branch(stage_repo)
    stage_repo.push_merge(BRANCH, author="Casey Person", by_hand="hand-edit.txt")
    number = seed_staged(store)

    plan = _plan(store, stage_repo)

    assert _reasons(plan) == {
        number: "Its branch has a commit by Casey Person, not by devops-roadmap[bot]."
    }


def test_a_person_merge_that_resolves_a_conflict_leaves_the_branch_out_and_names_the_author(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, api: GitHubApiFake
) -> None:
    push_staged_branch(stage_repo)
    stage_repo.push_conflict_merge(BRANCH, author="Casey Person")
    number = seed_staged(store)

    plan = _plan(store, stage_repo)

    assert _reasons(plan) == {
        number: "Its branch has a commit by Casey Person, not by devops-roadmap[bot]."
    }


@pytest.mark.parametrize(
    "status",
    [
        {"state": "closed", "draft": False, "merged": False},
        {"state": "closed", "draft": False, "merged": True},
    ],
)
def test_an_item_whose_pull_request_is_not_an_open_draft_is_left_out(
    store: InMemoryRoadmapStore,
    staged_repo: StageRepo,
    github_api: GitHubApiFake,
    status: dict[str, object],
) -> None:
    route_pull_status(github_api, status)
    number = seed_staged(store)

    plan = _plan(store, staged_repo)

    assert _reasons(plan) == {number: f"Its pull request #{PULL} is not an open draft."}


def test_an_open_plan_pull_request_ready_for_review_names_its_merge_wait(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, github_api: GitHubApiFake
) -> None:
    """A plan that the watch row marked ready is not a broken draft: it waits for a person (#3971)."""
    route_pull_status(github_api, {"state": "open", "draft": False, "merged": False})
    number = seed_staged(store)

    plan = _plan(store, staged_repo)

    assert _reasons(plan) == {
        number: f"Its plan pull request #{PULL} is ready for review and awaiting merge."
    }


# A plan whose first group changes a workflow file: `publish` writes it only after the merge (#9265).
WORKFLOW_TASKS = TASKS.replace(
    "Changes: `src/devops_cli/shout.py` (new), `tests/test_shout.py` (new).",
    "Changes: `src/devops_cli/shout.py` (new), `tests/test_shout.py` (new), "
    "`.github/workflows/example.yml`.",
)
# A plan that names a workflow file only in the Reads part of its group line and in a task
# sentence: it gives no `workflows` permission, so `implement` takes the item (#12402).
WORKFLOW_IN_READS_TASKS = TASKS.replace(
    "Reads: `CONTEXT.md`. Changes: `src/devops_cli/shout.py` (new), `tests/test_shout.py` (new).",
    "Reads: `CONTEXT.md`, `.github/workflows/example.yml`. Changes: "
    "`src/devops_cli/shout.py` (new), `tests/test_shout.py` (new).",
).replace(
    "- [ ] 1.1 Add `src/devops_cli/shout.py`",
    "- [ ] 1.1 Add `src/devops_cli/shout.py` and read `.github/workflows/example.yml`",
)


@pytest.mark.parametrize("staged_tasks", [WORKFLOW_IN_READS_TASKS])
def test_an_open_plan_that_names_a_workflow_file_only_in_reads_takes_the_branch(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake
) -> None:
    number = seed_staged(store)

    plan = _plan(store, staged_repo)

    held = store.item(number)
    assert held is not None
    assert (plan.selected, plan.left_out) == ((ImplementTarget(held, BRANCH, PULL),), ())


@pytest.mark.parametrize("staged_tasks", [WORKFLOW_TASKS])
def test_an_open_plan_that_names_a_workflow_file_waits_for_its_merge(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake
) -> None:
    """The text of the plan branch gives no `workflows` permission, so a run before the merge
    stops at the push. The item waits for a person to merge the plan (#9265)."""
    number = seed_staged(store)

    plan = _plan(store, staged_repo)

    assert (plan.selected, _reasons(plan)) == (
        (),
        {
            number: "Its plan names the workflow file `.github/workflows/example.yml`, so the "
            "plan must merge first."
        },
    )


def test_a_merged_plan_that_names_a_workflow_file_takes_the_pushed_branch(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, api: GitHubApiFake
) -> None:
    """After the merge, `publish` reads the workflow files of the merged plan, so the branch that
    is still on `origin` is taken (#9265)."""
    push_staged_branch(stage_repo, tasks=WORKFLOW_TASKS)
    merge_plan(stage_repo, tasks=WORKFLOW_TASKS)
    number = seed_staged(store)

    plan = _plan(store, stage_repo)

    held = store.item(number)
    assert held is not None
    assert (plan.selected, plan.left_out) == ((ImplementTarget(held, BRANCH, PULL),), ())


def test_an_item_that_a_stage_job_checked_out_is_left_out(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake
) -> None:
    """A stage Job revises the plan and pushes a new head, so the draft of the item is not the
    plan that the implement job runs (#8001)."""
    number = seed_staged(store)
    item = store.item(number)
    assert item is not None
    store.set_marks(item, {StageRecordKey.JOB: "devops-cli-stage-project-1-0a1b2c"})

    plan = _plan(store, staged_repo)

    assert (plan.selected, _reasons(plan)) == (
        (),
        {number: "Stage Job devops-cli-stage-project-1-0a1b2c works on the item."},
    )


def test_an_item_that_a_worktree_holds_is_left_out(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake
) -> None:
    number = seed_staged(store)
    staged_repo.git("fetch", "-q", "origin", BRANCH)
    held = staged_repo.clone.parent / "held"
    staged_repo.git("worktree", "add", "-q", "--track", "-b", BRANCH, str(held), f"origin/{BRANCH}")

    plan = _plan(store, staged_repo)

    assert list(_reasons(plan)) == [number]
    assert "worktree" in _reasons(plan)[number]


def test_an_item_that_is_named_is_judged_by_its_own_state_and_not_by_the_filter(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake
) -> None:
    number = seed_staged(store, labels=("type/bug", "effort/high"))

    plan = _plan(store, staged_repo, item=number)

    assert [target.item.number for target in plan.selected] == [number]


def test_a_named_issue_that_is_no_item_is_left_out(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake
) -> None:
    plan = _plan(store, staged_repo, item=99)

    assert _reasons(plan) == {99: MESSAGES.roadmap.item_left_missing}


def test_a_named_onboarding_issue_is_left_out_with_the_onboarding_reason(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake
) -> None:
    """The onboarding issue of the Service is a status record, so the implement selection names
    that reason (#8469, #8949)."""
    from devops_cli.config.constants import CONST_ROADMAP_ONBOARD_ISSUE_MARKER

    number = store.seed_issue(
        "chore(repo): onboard repository dependencies",
        body=f"{CONST_ROADMAP_ONBOARD_ISSUE_MARKER}\n\nMissing: `openspec/config.yaml`.\n",
        fields={ItemField.PRIORITY: "P2-Medium"},
        author_association="OWNER",
    )

    plan = _plan(store, staged_repo, item=number)

    assert _reasons(plan) == {number: MESSAGES.roadmap.item_left_onboarding}


def test_a_named_issue_of_a_skipped_author_is_left_out_with_the_bot_author_reason(
    store: InMemoryRoadmapStore,
    staged_repo: StageRepo,
    api: GitHubApiFake,
    config: Callable[..., Path],
) -> None:
    """A bot of `roadmap.skip_authors` owns its issue, so the implement selection names that
    filter (#6038, #8949)."""
    config(roadmap={"skip_authors": ["another-tool[bot]"]})
    number = store.seed_issue(
        "Dependency Dashboard",
        body="The tool writes this issue again each run.",
        fields={ItemField.PRIORITY: "P2-Medium"},
        author_login="another-tool[bot]",
    )

    plan = _plan(store, staged_repo, item=number)

    assert _reasons(plan) == {number: MESSAGES.roadmap.item_left_skipped_author}


def test_the_job_leaves_every_item_out_when_no_app_slug_is_set(
    store: InMemoryRoadmapStore,
    staged_repo: StageRepo,
    api: GitHubApiFake,
    config: Callable[..., Path],
) -> None:
    config(service={"github_app": {"slug": None}})
    number = seed_staged(store)

    plan = _plan(store, staged_repo)

    assert "service.github_app.slug" in _reasons(plan)[number]


def test_a_filter_that_names_an_unknown_family_is_refused() -> None:
    from devops_cli.exceptions import ValidationError

    with pytest.raises(ValidationError) as raised:
        parse_implement_filters(("color=red",))
    assert raised.value.error_code == "VALIDATION_ERROR"


def test_a_dry_run_lists_the_requests_of_a_run_and_makes_none(
    github_api: GitHubApiFake, process_fake: ProcessFake
) -> None:
    plan = dry_run_implement(STAGE_REPO, item=7, limit=1)

    commands = [" ".join(request.argv) for request in plan.requests + plan.write_requests]
    assert (
        plan.dry_run,
        plan.selected,
        github_api.requested,
        process_fake.calls,
        any("pulls/<pull request>" in command for command in commands),
        any(command.endswith("pr ready <pull request>") for command in commands),
        any("rebase origin/main" in command for command in commands),
    ) == (True, (), [], [], True, False, True)


@pytest.mark.parametrize(
    ("owner", "reason"),
    [
        ("owner/human", "It is claimed by human."),
        ("owner/agent", "It is claimed by agent."),
    ],
)
def test_an_item_that_an_agent_or_a_person_claimed_is_left_out(
    store: InMemoryRoadmapStore,
    staged_repo: StageRepo,
    api: GitHubApiFake,
    owner: str,
    reason: str,
) -> None:
    number = seed_staged(store, labels=("type/bug", "effort/low", owner))

    plan = _plan(store, staged_repo)

    assert (plan.selected, _reasons(plan)) == ((), {number: reason})


def test_a_named_item_that_an_agent_claimed_is_left_out(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake
) -> None:
    number = seed_staged(store, labels=("type/bug", "effort/low", "owner/agent"))

    plan = _plan(store, staged_repo, item=number)

    assert (plan.selected, _reasons(plan)) == ((), {number: "It is claimed by agent."})


def test_an_item_that_the_service_holds_is_selected(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake
) -> None:
    number = seed_staged(store, labels=("type/bug", "effort/low", "owner/service"))

    plan = _plan(store, staged_repo)

    assert [target.item.number for target in plan.selected] == [number]


def test_the_probe_past_the_limit_is_judged_and_the_plan_says_it_passes_every_rule(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake
) -> None:
    first = seed_staged(store, priority="P0-Critical")
    push_staged_branch(staged_repo, number=2)
    route_pull_status(api, pull=6, branch=branch_of(2))
    second = seed_staged(store, pull=6)

    plain = _plan(store, staged_repo)
    probed = _plan(store, staged_repo, probe=second)

    assert (
        [t.item.number for t in plain.selected],
        plain.beyond,
        [t.item.number for t in probed.selected],
        probed.beyond,
    ) == ([first], (), [first], (second,))


# ── The effort passes (#3385) ───────────────────────────────────────────────────────────────


@pytest.fixture
def one_effort_value(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """The setting `roadmap.implement.effort` holds `low` only, for one test."""
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_IMPLEMENT_EFFORT", "low")
    settings.reset_settings_cache()
    yield
    monkeypatch.undo()
    settings.reset_settings_cache()


def test_a_low_effort_item_is_taken_before_a_medium_effort_item_of_a_higher_priority(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake
) -> None:
    low = seed_staged(store, labels=("type/bug", "effort/low"), priority="P2-Medium")
    push_staged_branch(staged_repo, number=2)
    route_pull_status(api, pull=6, branch=branch_of(2))
    seed_staged(store, labels=("type/bug", "effort/medium"), priority="P0-Critical", pull=6)

    plan = _plan(store, staged_repo)

    assert ([target.item.number for target in plan.selected], plan.left_out) == (
        [low],
        (),
    )


def test_a_medium_effort_item_is_taken_when_no_low_effort_item_is_selectable(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake
) -> None:
    number = seed_staged(store, labels=("type/bug", "effort/medium"))

    plan = _plan(store, staged_repo)

    assert [target.item.number for target in plan.selected] == [number]


def test_a_high_effort_item_is_not_taken_by_the_default_effort_set(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake
) -> None:
    seed_staged(store, labels=("type/bug", "effort/high"))

    plan = _plan(store, staged_repo)

    assert (plan.selected, plan.left_out) == ((), ())


def test_a_claimed_low_effort_item_lets_the_fallback_pass_take_a_medium_effort_item(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake
) -> None:
    claimed = seed_staged(store, labels=("type/bug", "effort/low", "owner/agent"))
    push_staged_branch(staged_repo, number=2)
    route_pull_status(api, pull=6, branch=branch_of(2))
    medium = seed_staged(store, labels=("type/bug", "effort/medium"), pull=6)

    plan = _plan(store, staged_repo)

    assert ([target.item.number for target in plan.selected], _reasons(plan)) == (
        [medium],
        {claimed: "It is claimed by agent."},
    )


def test_an_explicit_effort_filter_replaces_the_effort_set(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake
) -> None:
    high = seed_staged(store, labels=("type/bug", "effort/high"))

    plan = _plan(store, staged_repo, "effort=high")

    assert [target.item.number for target in plan.selected] == [high]


def test_a_set_of_one_effort_value_takes_no_medium_effort_item(
    one_effort_value: None,
    store: InMemoryRoadmapStore,
    staged_repo: StageRepo,
    api: GitHubApiFake,
) -> None:
    seed_staged(store, labels=("type/bug", "effort/medium"))

    plan = _plan(store, staged_repo)

    assert (plan.selected, plan.left_out) == ((), ())


def test_a_run_that_takes_a_medium_effort_item_names_the_fallback_pass(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake
) -> None:
    seed_staged(store, labels=("type/bug", "effort/medium"))

    plan = _plan(store, staged_repo)
    report = render_implement_plan(plan)

    assert (plan.effort, plan.fallback, "Effort pass: medium." in report) == (
        "medium",
        True,
        True,
    )
    assert "This run uses the fallback pass." in report


def test_a_run_that_takes_a_low_effort_item_names_the_first_pass(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake
) -> None:
    seed_staged(store, labels=("type/bug", "effort/low"))

    plan = _plan(store, staged_repo)
    report = render_implement_plan(plan)

    assert (plan.effort, plan.fallback, "Effort pass: low." in report) == (
        "low",
        False,
        True,
    )
    assert "fallback pass" not in report


def test_a_run_of_an_explicit_effort_filter_names_its_pass_and_no_fallback(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake
) -> None:
    seed_staged(store, labels=("type/bug", "effort/high"))

    plan = _plan(store, staged_repo, "effort=high")
    report = render_implement_plan(plan)

    assert (plan.effort, plan.fallback, "Effort pass: high." in report) == (
        "high",
        False,
        True,
    )
    assert "fallback pass" not in report


def _checks(bucket: CheckBucket, name: str = "Static Analysis") -> CheckVerdictSummary:
    return CheckVerdictSummary(items=[PRCheckItem(name=name, state="failure", bucket=bucket)])


def _with_head(api: GitHubApiFake, *, head: str = "head-sha") -> None:
    route_pull_status(api, {**OPEN_DRAFT, "head": {"sha": head}})


@pytest.mark.parametrize(
    ("bucket", "reason"),
    [
        (CheckBucket.FAIL, "The check Static Analysis failed."),
        (
            CheckBucket.CANCEL,
            "The check Static Analysis of its plan pull request was cancelled.",
        ),
        (
            CheckBucket.PENDING,
            "The check Static Analysis of its plan pull request still runs.",
        ),
    ],
)
def test_a_check_of_the_plan_pull_request_that_did_not_pass_leaves_the_item_out(
    store: InMemoryRoadmapStore,
    staged_repo: StageRepo,
    api: GitHubApiFake,
    bucket: CheckBucket,
    reason: str,
) -> None:
    """A failed, cancelled or pending check of the plan pull request holds the item back
    (#3976)."""
    _with_head(api)
    number = seed_staged(store)

    plan = _plan(store, staged_repo, check_reader=lambda owner, name, sha: _checks(bucket))

    assert _reasons(plan) == {number: reason}
    assert plan.selected == ()


def test_an_unread_check_of_the_plan_pull_request_leaves_the_item_out(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake
) -> None:
    _with_head(api)
    number = seed_staged(store)
    unread = CheckVerdictSummary(unread_reason="GitHub is not reachable")

    plan = _plan(store, staged_repo, check_reader=lambda owner, name, sha: unread)

    assert _reasons(plan) == {
        number: "The checks of its plan pull request cannot be read: GitHub is not reachable."
    }


def test_every_passing_check_of_the_plan_pull_request_selects_the_item_and_reads_the_head_once(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake
) -> None:
    _with_head(api)
    number = seed_staged(store)
    calls: list[tuple[str, str, str]] = []
    passed = _checks(CheckBucket.PASS)

    def read(owner: str, name: str, sha: str) -> CheckVerdictSummary:
        calls.append((owner, name, sha))
        return passed

    plan = _plan(store, staged_repo, check_reader=read)

    assert ([target.item.number for target in plan.selected], calls) == (
        [number],
        [(STAGE_REPO.split("/", 1)[0], STAGE_REPO.split("/", 1)[1], "head-sha")],
    )


def test_a_draft_whose_head_branch_is_not_the_branch_of_the_item_is_not_its_draft(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, github_api: GitHubApiFake
) -> None:
    """The record names the draft by its number, and the head branch of that pull request is not
    the branch of the item (#7347): the job leaves the item out, as for a pull request that is no
    open draft."""
    other = {**OPEN_DRAFT, "head": {"ref": "feat/4107-add-the-rows", "sha": ""}}
    route_pull_status(github_api, other)
    number = seed_staged(store)

    plan = _plan(store, staged_repo)

    assert (plan.selected, _reasons(plan)) == (
        (),
        {number: f"Its pull request #{PULL} is not an open draft."},
    )


def test_judge_marks_planned_and_staged_targets_when_plan_is_older_than_text(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, github_api: GitHubApiFake
) -> None:
    """Both Staged and Planned targets are marked when stage.text_hash differs from the current
    body outside refine and review.text does not match the current hash (#8959)."""
    route_pull_status(github_api)
    staged_num = seed_staged(store)
    staged_item = store.item(staged_num)
    assert staged_item is not None
    push_staged_branch(stage_repo, number=staged_num)
    store.set_marks(staged_item, {StageRecordKey.TEXT_HASH: "stale-hash"})

    plan = _plan(store, stage_repo, item=staged_num)
    assert len(plan.selected) == 1
    assert getattr(plan.selected[0], "plan_older", False) is True
    assert "revis" in render_implement_plan(plan).lower()

    # Equal hash -> not marked
    current_hash = body_hashes(staged_item.body)[0]
    store.set_marks(staged_item, {StageRecordKey.TEXT_HASH: current_hash})
    assert (
        getattr(_plan(store, stage_repo, item=staged_num).selected[0], "plan_older", None) is False
    )

    # Missing hash -> not marked
    store.set_marks(staged_item, {StageRecordKey.TEXT_HASH: None})
    assert (
        getattr(_plan(store, stage_repo, item=staged_num).selected[0], "plan_older", None) is False
    )

    # Stale stage.text_hash answered by matching review.text -> not marked
    store.set_marks(
        staged_item,
        {StageRecordKey.TEXT_HASH: "stale-hash", ReviewRecordKey.TEXT: current_hash},
    )
    assert (
        getattr(_plan(store, stage_repo, item=staged_num).selected[0], "plan_older", None) is False
    )

    # Planned item with stale stage.text_hash -> marked
    planned_num = seed_staged(store, record=False)
    planned_item = store.item(planned_num)
    assert planned_item is not None
    merge_plan(stage_repo, number=planned_num)
    store.set_marks(planned_item, {StageRecordKey.TEXT_HASH: "stale-hash"})
    planned_plan = _plan(store, stage_repo, item=planned_num)
    assert len(planned_plan.selected) == 1
    assert getattr(planned_plan.selected[0], "plan_older", False) is True
    assert "revis" in render_implement_plan(planned_plan).lower()
