"""`devops roadmap stage`: which items the job takes, and why it leaves the others out (#2654)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from devops_cli.config.constants import (
    CONST_ROADMAP_IMPLEMENT_FILE_MAX_TOKENS,
    CONST_ROADMAP_LABELS_PATH,
)
from devops_cli.config.defaults import (
    DEFAULT_ROADMAP_STAGE_FILTER,
    DEFAULT_ROADMAP_STAGE_PLANNED_LIMIT,
)
from devops_cli.exceptions import ValidationError
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.intake.intake import apply_intake, plan_intake
from devops_cli.roadmap.intake.intake_model import (
    ModelProposal,
    ProposalRequest,
    publish_fallback_count,
)
from devops_cli.roadmap.planned import PlannedChanges
from devops_cli.roadmap.refine.refine import DependencyGraph
from devops_cli.roadmap.stage.stage import (
    LeftOut,
    StageFilter,
    StageSelection,
    named_items,
    parse_filters,
    select_stageable,
)
from devops_cli.roadmap.steps.retitle import run_retitle_step
from devops_cli.roadmap.stores.store import (
    CloseReason,
    GitHubState,
    Item,
    ItemField,
    RefineRecordKey,
    StageRecordKey,
    install_roadmap_store,
    reset_roadmap_store,
)
from tests.support.call_counts import calls_of
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.paths import REPO_ROOT

REPO = "example/roadmap"
BUG = ("type/bug",)
NO_PLANS = PlannedChanges("main", {}, {})


def _no_holder(_issue: int, _branch: str) -> str | None:
    return None


def _held_reason(issue: int, branch: str) -> str:
    return f"Issue {issue} is held by the branch origin/{branch}."


def _held_holder(issue: int, branch: str) -> str:
    return _held_reason(issue, branch)


def _seed(
    store: InMemoryRoadmapStore,
    title: str = "fix(roadmap): the job drops a comment",
    *,
    status: str = "Ready",
    priority: str = "P1-High",
    labels: tuple[str, ...] = BUG,
    body: str = "",
    author: str = "OWNER",
    author_login: str | None = None,
    state: GitHubState = GitHubState.OPEN,
    sub_issues: int = 0,
) -> int:
    return store.seed_issue(
        title,
        body=body,
        labels=labels,
        fields={ItemField.STATUS: status, ItemField.PRIORITY: priority},
        author_association=author,
        author_login=author_login,
        state=state,
        sub_issues=sub_issues,
    )


def _select(
    store: InMemoryRoadmapStore,
    *filters: str,
    holder_of: Callable[[int, str], str | None] = _no_holder,
    planned: PlannedChanges = NO_PLANS,
    item: int | None = None,
    limit: int = 3,
    planned_limit: int = DEFAULT_ROADMAP_STAGE_PLANNED_LIMIT,
    probe: int | None = None,
) -> StageSelection:
    return select_stageable(
        store,
        filters=parse_filters(filters),
        holder_of=holder_of,
        planned=planned,
        item_number=item,
        limit=limit,
        planned_limit=planned_limit,
        probe=probe,
    )


def _numbers(selection: StageSelection) -> list[int]:
    return [target.item.number for target in selection.selected]


def _reasons(selection: StageSelection) -> dict[int, str]:
    return {left.number: left.reason for left in selection.left_out}


@pytest.fixture
def store() -> InMemoryRoadmapStore:
    return InMemoryRoadmapStore(repo=REPO)


def test_the_default_filter_names_every_ready_item(store: InMemoryRoadmapStore) -> None:
    bug = _seed(store)
    docs = _seed(store, "docs(k8s): fix a path", priority="P2-Medium", labels=("type/docs",))
    chore = _seed(store, "chore(deps): bump a tool", priority="P3-Low", labels=("type/chore",))
    _seed(store, status="New")
    _seed(store, status="In Progress", priority="P0-Critical")

    selection = _select(store, *DEFAULT_ROADMAP_STAGE_FILTER)

    assert _numbers(selection) == [bug, docs, chore]
    assert selection.left_out == ()


def test_a_ready_p0_item_goes_before_a_ready_p3_item_under_the_default_filter(
    store: InMemoryRoadmapStore,
) -> None:
    chore = _seed(store, "chore(deps): bump a tool", priority="P3-Low", labels=("type/chore",))
    feature = _seed(store, "feat(cli): add a flag", priority="P2-Medium", labels=("type/feature",))
    docs = _seed(store, "docs(k8s): fix a path", priority="P0-Critical", labels=("type/docs",))

    selection = _select(store, *DEFAULT_ROADMAP_STAGE_FILTER, limit=2)

    assert _numbers(selection) == [docs, feature]
    assert chore not in _numbers(selection)


def test_a_staged_item_takes_the_type_of_its_title_not_fix(store: InMemoryRoadmapStore) -> None:
    feature = _seed(store, "feat(cli): add a flag", labels=("type/feature",))
    docs = _seed(store, "docs(k8s): fix a path", labels=("type/docs",))
    tests = _seed(store, "test(cli): hold a flag", labels=("type/test",))

    selection = _select(store, *DEFAULT_ROADMAP_STAGE_FILTER)

    assert {target.item.number: target.branch for target in selection.selected} == {
        feature: f"feat/{feature}-add-a-flag",
        docs: f"docs/{docs}-fix-a-path",
        tests: f"test/{tests}-hold-a-flag",
    }


def test_values_of_one_family_are_alternatives_and_families_all_apply(
    store: InMemoryRoadmapStore,
) -> None:
    p2 = _seed(store, priority="P2-Medium", labels=("type/chore",))
    p3 = _seed(store, priority="P3-Low", labels=("type/chore",))
    _seed(store, priority="P1-High", labels=("type/chore",))
    _seed(store, priority="P2-Medium", status="New", labels=("type/chore",))

    selection = _select(
        store, "priority=p2-medium", "priority=p3-low", "status=ready", "type=chore"
    )

    assert _numbers(selection) == [p2, p3]


def test_a_filter_with_no_status_family_still_takes_only_ready_items(
    store: InMemoryRoadmapStore,
) -> None:
    ready = _seed(store)
    fresh = _seed(store, status="New")
    unset = store.seed_issue(
        "fix(roadmap): the job drops a label",
        labels=BUG,
        fields={ItemField.PRIORITY: "P1-High"},
    )

    selection = _select(store, "type=bug")

    assert _numbers(selection) == [ready]
    reasons = _reasons(selection)
    assert "Status New" in reasons[fresh]
    assert "Status none" in reasons[unset]


def test_a_filter_family_that_is_not_listed_is_refused() -> None:
    with pytest.raises(ValidationError) as refused:
        parse_filters(["color=red"])

    assert "status, priority, type, value, effort" in str(refused.value)


@pytest.mark.parametrize("option", ["status", "=ready", "status="])
def test_a_filter_without_a_family_and_a_value_is_refused(option: str) -> None:
    with pytest.raises(ValidationError) as raised:
        parse_filters([option])
    assert raised.value.error_code == "VALIDATION_ERROR"


@pytest.mark.parametrize(
    ("filters", "labels", "status", "reason"),
    [
        (("status=blocked",), BUG, "Blocked", "Status Blocked"),
        (("status=in-progress",), BUG, "In Progress", "Status In Progress"),
        (("status=in-review",), BUG, "In Review", "Status In Review"),
        (("status=ready",), (*BUG, "needs-split"), "Ready", "needs-split"),
    ],
)
def test_an_item_that_is_started_or_to_split_is_left_out(
    store: InMemoryRoadmapStore,
    filters: tuple[str, ...],
    labels: tuple[str, ...],
    status: str,
    reason: str,
) -> None:
    number = _seed(store, status=status, labels=labels)

    selection = _select(store, *filters, "priority=p1-high")

    assert selection.selected == ()
    assert reason in _reasons(selection)[number]


@pytest.mark.parametrize(
    ("labels", "sub_issues"),
    [(("type/epic",), 0), (BUG, 2), (("type/epic",), 3)],
    ids=["epic-label", "sub-issues", "epic-with-sub-issues"],
)
def test_a_tracker_is_left_out_under_the_wide_default_filter(
    store: InMemoryRoadmapStore, labels: tuple[str, ...], sub_issues: int
) -> None:
    tracker = _seed(store, "feat(roadmap): the tracker", labels=labels, sub_issues=sub_issues)
    plain = _seed(store, "fix(roadmap): a plain bug")

    selection = _select(store, *DEFAULT_ROADMAP_STAGE_FILTER)

    assert _numbers(selection) == [plain]
    assert "tracker" in _reasons(selection)[tracker]


def test_an_item_of_an_account_without_write_access_is_left_out(
    store: InMemoryRoadmapStore,
) -> None:
    number = _seed(store, author="NONE")

    selection = _select(store)

    assert selection.selected == ()
    assert "NONE" in _reasons(selection)[number]


def test_an_item_that_depends_on_an_open_issue_is_left_out(store: InMemoryRoadmapStore) -> None:
    blocker = _seed(store, status="New", priority="P2-Medium")
    closed = _seed(store, state=GitHubState.CLOSED)
    waiting = _seed(store, body=f"### Dependencies\n#{blocker}, #{closed}\n")
    free = _seed(store, body=f"### Dependencies\n#{closed}\n")

    selection = _select(store)

    assert _numbers(selection) == [free]
    assert f"#{blocker}" in _reasons(selection)[waiting]


def test_an_item_whose_dependencies_name_its_parent_tracker_is_staged(
    store: InMemoryRoadmapStore,
) -> None:
    """The Dependencies section of a Ready item names its open parent tracker, which closes only
    after the item: the tracker is no blocker, so the job stages the item (#6450)."""
    tracker = _seed(store, "feat(roadmap): the plan", status="New")
    number = _seed(store, body=f"### Dependencies\n\n#{tracker}\n")
    store.add_sub_issue(tracker, number)

    assert _numbers(_select(store)) == [number]


def test_an_item_whose_record_names_its_parent_tracker_is_staged(
    store: InMemoryRoadmapStore,
) -> None:
    """The record of a Ready item names its open parent tracker as a blocker: the tracker is no
    blocker of its sub-issue, so the job stages the item (#6450)."""
    tracker = _seed(store, "feat(roadmap): the plan", status="New")
    number = _seed(store)
    store.add_sub_issue(tracker, number)
    item = store.item(number)
    assert item is not None
    store.set_marks(item, {RefineRecordKey.BLOCKED_BY: str(tracker)})

    assert _numbers(_select(store)) == [number]


def test_an_item_that_names_another_tracker_waits_on_its_open_sub_issues(
    store: InMemoryRoadmapStore,
) -> None:
    """The Dependencies section of a Ready item names another open tracker with one open sub-issue:
    the reason names the sub-issue and not the tracker (#6450)."""
    tracker = _seed(store, "feat(roadmap): another plan", status="New")
    part = _seed(store, "fix(roadmap): a part of the plan", status="New")
    store.add_sub_issue(tracker, part)
    number = _seed(store, body=f"### Dependencies\n\n#{tracker}\n")

    assert _reasons(_select(store))[number] == MESSAGES.roadmap.stage_left_dependency.format(
        issues=f"#{part}"
    )


def test_a_dependency_cycle_names_the_cycle_in_the_reason(store: InMemoryRoadmapStore) -> None:
    """The Dependencies section of A names the open B, and the record of B names A, so the reason
    for A names the path back to A and not only the open issue B (#6449). An item whose open
    dependency is in no cycle keeps the open-issue reason."""
    blocker = _seed(store, status="New", priority="P2-Medium")
    waiting = _seed(store, body=f"### Dependencies\n#{blocker}\n")
    blocker_item = store.item(blocker)
    assert blocker_item is not None
    store.set_marks(blocker_item, {RefineRecordKey.BLOCKED_BY: str(waiting)})
    single = _seed(store, status="New", priority="P2-Medium")
    outside = _seed(store, body=f"### Dependencies\n#{single}\n")

    selection = _select(store)

    reasons = _reasons(selection)
    assert f"#{waiting} → #{blocker} → #{waiting}" in reasons[waiting]
    assert reasons[outside] == MESSAGES.roadmap.stage_left_dependency.format(issues=f"#{single}")
    assert "→" not in reasons[outside]


def test_a_selection_builds_one_dependency_graph_for_its_items(
    store: InMemoryRoadmapStore,
) -> None:
    """Three items depend on one open issue: the selection leaves each out with the open-issue
    reason and builds the dependency graph once, on the first of them (#6516)."""
    blocker = _seed(store, status="New", priority="P2-Medium")
    waiting = [_seed(store, body=f"### Dependencies\n#{blocker}\n") for _ in range(3)]

    with calls_of(DependencyGraph.of) as builds:
        selection = _select(store)

    reason = MESSAGES.roadmap.stage_left_dependency.format(issues=f"#{blocker}")
    assert (len(builds), [_reasons(selection).get(number) for number in waiting]) == (
        1,
        [reason, reason, reason],
    )


def test_an_item_with_an_open_blocker_of_another_repository_is_left_out(
    store: InMemoryRoadmapStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The Dependencies section names `dan-petty/infra#7` while that issue is open, so the job
    leaves the item out with the open-issue reason; the round after the close takes it (#6519)."""
    infra = "dan-petty/infra"
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_REPOS", f'["{REPO}", "{infra}"]')
    other = InMemoryRoadmapStore(repo=infra)
    other.seed_visibility(is_private=True)
    other.seed_issue("The cluster needs the node", fields={ItemField.PRIORITY: "P2-Medium"})

    def fake_store(repo_name: str, **_kwargs: Any) -> Any:
        assert repo_name == infra
        return other

    number = _seed(store, body=f"### Dependencies\n\n{infra}#1\n")
    install_roadmap_store(fake_store)
    try:
        while_open = _reasons(_select(store)).get(number)
        other.as_actor("alice").close_by_hand(1, CloseReason.COMPLETED)
        after_close = _numbers(_select(store))
    finally:
        reset_roadmap_store()

    assert while_open == MESSAGES.roadmap.stage_left_dependency.format(issues=f"{infra}#1")
    assert after_close == [number]


def test_a_selection_whose_dependencies_are_closed_builds_no_dependency_graph(
    store: InMemoryRoadmapStore,
) -> None:
    """The items name only a closed issue, so no dependency is open and the selection builds no
    dependency graph (#6516)."""
    closed = _seed(store, state=GitHubState.CLOSED)
    free = [_seed(store, body=f"### Dependencies\n#{closed}\n") for _ in range(2)]

    with calls_of(DependencyGraph.of) as builds:
        selection = _select(store)

    assert (len(builds), _numbers(selection)) == (0, free)


def test_an_item_that_names_an_open_issue_by_its_quoted_title_is_left_out(
    store: InMemoryRoadmapStore,
) -> None:
    """A quoted title in the Dependencies section names the issue with that title (#4803)."""
    blocker = _seed(store, "feat(roadmap): keep schedules in Valkey", status="New")
    _seed(store, "feat(roadmap): run refine in a pod", state=GitHubState.CLOSED)
    waiting = _seed(
        store,
        body=(
            "### Dependencies\n\n"
            '- "feat(roadmap): keep schedules in Valkey".\n'
            "- “feat(roadmap): run refine in a pod”.\n"
        ),
    )
    free = _seed(store, body='### Dependencies\n\n- "feat(roadmap): run refine in a pod".\n')

    selection = _select(store)

    assert (_numbers(selection), _reasons(selection).get(waiting)) == (
        [free],
        MESSAGES.roadmap.stage_left_dependency.format(issues=f"#{blocker}"),
    )


def test_a_copy_of_an_outside_account_changes_no_wait_of_a_ready_item(
    store: InMemoryRoadmapStore,
) -> None:
    """Any account can open an issue with the title of a blocker, and intake can place it. The copy
    hides no open blocker and holds no item whose blocker closed (#11483)."""
    titles = {
        "feat(roadmap): keep schedules in Valkey": GitHubState.OPEN,
        "feat(roadmap): run refine in a pod": GitHubState.CLOSED,
    }
    blocker, _ = [_seed(store, title, status="New", state=state) for title, state in titles.items()]
    waiting, free = [_seed(store, body=f'### Dependencies\n\n- "{title}".\n') for title in titles]
    for title in titles:
        _seed(store, title, status="New", author="NONE", author_login="someone")

    selection = _select(store)

    assert (_numbers(selection), _reasons(selection).get(waiting)) == (
        [free],
        MESSAGES.roadmap.stage_left_dependency.format(issues=f"#{blocker}"),
    )


def test_a_held_item_is_left_out_with_the_sentence_of_its_holder(
    store: InMemoryRoadmapStore,
) -> None:
    held = _seed(store)
    free = _seed(store)

    selection = _select(
        store,
        holder_of=lambda issue, _branch: (
            f"Issue {issue} is held by the branch origin/fix/{issue}-x." if issue == held else None
        ),
    )

    assert _numbers(selection) == [free]
    assert _reasons(selection) == {held: f"Issue {held} is held by the branch origin/fix/{held}-x."}


def test_the_holder_is_asked_about_the_new_branch_of_the_item(
    store: InMemoryRoadmapStore,
) -> None:
    number = _seed(store)
    asked: list[tuple[int, str]] = []

    def holder(issue: int, branch: str) -> str | None:
        asked.append((issue, branch))
        return None

    _select(store, holder_of=holder)

    assert asked == [(number, f"fix/{number}-the-job-drops-a-comment")]


def test_an_item_with_a_folder_on_the_default_branch_is_left_out_by_its_issue_number_alone(
    store: InMemoryRoadmapStore,
) -> None:
    planned, archived, free = _seed(store), _seed(store), _seed(store)
    plans = PlannedChanges(
        "trunk", {planned: f"{planned}-any-slug"}, {archived: f"2026-10-28-{archived}-old"}
    )

    selection = _select(store, planned=plans)

    assert _numbers(selection) == [free]
    assert _reasons(selection) == {
        planned: f"Its plan is on trunk: the change folder `{planned}-any-slug` is there.",
        archived: (
            f"Its change is archived on trunk: the folder `2026-10-28-{archived}-old` is there."
        ),
    }


@pytest.mark.parametrize(
    ("title", "reason"),
    [
        ("the job drops a comment", "Conventional Commit type"),
        ("fix(roadmap): ✨", "word for the branch name"),
        ("wip: the job drops a comment", "The title type `wip` is not a type of the project"),
    ],
)
def test_a_title_that_gives_no_branch_name_is_left_out(
    store: InMemoryRoadmapStore, title: str, reason: str
) -> None:
    number = _seed(store, title)

    selection = _select(store)

    assert selection.selected == ()
    assert reason in _reasons(selection)[number]


def test_the_branch_name_comes_from_the_title(store: InMemoryRoadmapStore) -> None:
    number = _seed(store, "fix(roadmap)!: The job drops a comment, again & again, in 9 steps")

    (target,) = _select(store).selected

    assert (target.item.number, target.branch, target.change) == (
        number,
        f"fix/{number}-the-job-drops-a-comment-again",
        f"{number}-the-job-drops-a-comment-again",
    )


def test_an_item_whose_text_looks_like_a_secret_is_left_out(store: InMemoryRoadmapStore) -> None:
    number = _seed(store, body="The key is ghp_" + "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8")

    selection = _select(store)

    assert selection.selected == ()
    assert "secret" in _reasons(selection)[number]


def test_an_item_with_a_recorded_split_waits_for_a_person(store: InMemoryRoadmapStore) -> None:
    number = _seed(store)
    item = store.item(number)
    assert item is not None
    store.set_marks(
        item,
        {
            StageRecordKey.NEEDS_SPLIT: "1. Group (50000 tokens)",
            StageRecordKey.FILE_CAP: str(CONST_ROADMAP_IMPLEMENT_FILE_MAX_TOKENS),
        },
    )

    assert _numbers(_select(store)) == []
    assert "1. Group (50000 tokens)" in _reasons(_select(store))[number]


def test_a_recorded_split_of_an_earlier_measure_does_not_stop_the_item(
    store: InMemoryRoadmapStore,
) -> None:
    number = _seed(store)
    item = store.item(number)
    assert item is not None
    store.set_marks(item, {StageRecordKey.NEEDS_SPLIT: "1. Group (50000 tokens)"})
    store.set_marks(
        item, {StageRecordKey.FILE_CAP: str(CONST_ROADMAP_IMPLEMENT_FILE_MAX_TOKENS + 1)}
    )

    assert _numbers(_select(store)) == [number]


def test_the_limit_caps_the_run_by_priority_and_then_by_number(
    store: InMemoryRoadmapStore,
) -> None:
    first = _seed(store)
    second = _seed(store)
    critical = _seed(store, priority="P0-Critical")
    _seed(store)

    assert _numbers(_select(store, limit=3)) == [critical, first, second]
    assert _numbers(_select(store, limit=1)) == [critical]


def test_items_with_the_same_priority_go_by_number(
    store: InMemoryRoadmapStore,
) -> None:
    first = _seed(store)
    second = _seed(store)
    third = _seed(store)

    assert _numbers(_select(store)) == [first, second, third]


def test_one_item_by_number_ignores_the_filter(store: InMemoryRoadmapStore) -> None:
    number = _seed(store, priority="P3-Low", labels=("type/feature",))

    selection = _select(store, item=number)

    assert _numbers(selection) == [number]


@pytest.mark.parametrize("status", ["New", "In Progress", "Blocked"])
def test_one_item_by_number_must_be_ready(store: InMemoryRoadmapStore, status: str) -> None:
    number = _seed(store, status=status)

    selection = _select(store, item=number)

    assert selection.selected == ()
    assert f"Status {status}" in _reasons(selection)[number]


def test_one_item_by_number_must_be_open(store: InMemoryRoadmapStore) -> None:
    number = _seed(store, state=GitHubState.CLOSED)

    assert "closed" in _reasons(_select(store, item=number))[number]


def test_one_item_by_number_must_be_an_item(store: InMemoryRoadmapStore) -> None:
    number = store.seed_issue("fix(roadmap): an issue with no priority")

    selection = _select(store, item=number)

    assert selection.selected == ()
    assert selection.left_out == (LeftOut(number=number, reason=_reasons(selection)[number]),)
    assert "no Priority" in _reasons(selection)[number]


@pytest.mark.parametrize(
    ("owner", "reason"),
    [("owner/human", "It is claimed by human."), ("owner/agent", "It is claimed by agent.")],
)
def test_an_item_that_an_agent_or_a_person_claimed_is_left_out(
    store: InMemoryRoadmapStore, owner: str, reason: str
) -> None:
    number = _seed(store, labels=(*BUG, owner))

    selection = _select(store)

    assert (selection.selected, _reasons(selection)) == ((), {number: reason})


def test_a_named_item_that_an_agent_claimed_is_left_out(store: InMemoryRoadmapStore) -> None:
    number = _seed(store, labels=(*BUG, "owner/agent"))

    selection = _select(store, item=number)

    assert (selection.selected, _reasons(selection)) == (
        (),
        {number: "It is claimed by agent."},
    )


def test_an_item_that_the_service_holds_is_staged_as_one_with_no_owner(
    store: InMemoryRoadmapStore,
) -> None:
    held = _seed(store, labels=(*BUG, "owner/service"))

    assert _numbers(_select(store)) == [held]


# ── The reason of a filter, the limit and the shared texts (#2911) ────────────


def test_the_filter_names_the_family_the_item_misses_with_both_values(
    store: InMemoryRoadmapStore,
) -> None:
    held = store.item(_seed(store, labels=(*BUG, "effort/medium")))
    assert held is not None

    miss = parse_filters(("type=bug", "effort=low")).mismatch(held)

    assert miss == "The filter takes effort low. The item has effort medium."


def test_the_filter_lists_its_alternatives_and_says_none_for_a_family_the_item_lacks(
    store: InMemoryRoadmapStore,
) -> None:
    held = store.item(_seed(store))
    assert held is not None

    miss = parse_filters(("value=medium", "value=high")).mismatch(held)

    assert miss == "The filter takes value high or medium. The item has value none."


def test_an_item_that_the_filter_names_has_no_mismatch(store: InMemoryRoadmapStore) -> None:
    held = store.item(_seed(store, labels=(*BUG, "effort/low")))
    assert held is not None

    assert parse_filters(("type=bug", "effort=low")).mismatch(held) is None


def test_the_walk_judges_no_item_past_the_limit_unless_it_is_the_probe(
    store: InMemoryRoadmapStore,
) -> None:
    first = _seed(store, priority="P0-Critical")
    skipped = _seed(store, priority="P2-Medium", status="New")
    last = _seed(store, priority="P3-Low")

    plain = _select(store, "type=bug", limit=1)
    probed = _select(store, "type=bug", limit=1, probe=last)

    assert (_numbers(plain), plain.left_out, plain.beyond) == ([first], (), ())
    assert (_numbers(probed), probed.beyond, skipped in _reasons(probed)) == (
        [first],
        (last,),
        False,
    )


def test_the_probe_past_the_limit_that_breaks_a_rule_has_its_reason(
    store: InMemoryRoadmapStore,
) -> None:
    first = _seed(store, priority="P0-Critical")
    late = _seed(store, priority="P3-Low", status="New")

    selection = _select(store, "type=bug", limit=1, probe=late)

    assert (_numbers(selection), selection.beyond, set(_reasons(selection))) == (
        [first],
        (),
        {late},
    )


def test_a_named_issue_that_is_closed_has_the_shared_reason(store: InMemoryRoadmapStore) -> None:
    number = _seed(store, state=GitHubState.CLOSED)

    assert _reasons(_select(store, item=number)) == {number: MESSAGES.roadmap.item_left_closed}


def test_a_named_issue_that_is_no_item_has_the_shared_reason(store: InMemoryRoadmapStore) -> None:
    assert _reasons(_select(store, item=99)) == {99: MESSAGES.roadmap.item_left_missing}


def test_a_named_onboarding_issue_has_the_onboarding_reason(store: InMemoryRoadmapStore) -> None:
    """The onboarding issue of the Service is a status record, so no job takes it and the stage
    selection names that reason (#8469, #8949)."""
    from devops_cli.config.constants import CONST_ROADMAP_ONBOARD_ISSUE_MARKER

    number = _seed(
        store,
        "chore(repo): onboard repository dependencies",
        body=f"{CONST_ROADMAP_ONBOARD_ISSUE_MARKER}\n\nMissing: `openspec/config.yaml`.\n",
    )

    assert _reasons(_select(store, item=number)) == {number: MESSAGES.roadmap.item_left_onboarding}


def test_a_named_issue_of_a_skipped_author_has_the_bot_author_reason(
    store: InMemoryRoadmapStore, config: Callable[..., Path]
) -> None:
    """A bot of `roadmap.skip_authors` owns its issue, so the stage selection names that filter
    (#6038, #8949)."""
    config(roadmap={"skip_authors": ["another-tool[bot]"]})
    number = _seed(store, "Dependency Dashboard", author_login="another-tool[bot]")

    assert _reasons(_select(store, item=number)) == {
        number: MESSAGES.roadmap.item_left_skipped_author
    }


def _seed_planned(store: InMemoryRoadmapStore, count: int) -> None:
    for number in range(count):
        _seed(store, f"fix(roadmap): planned item {number}", status="Planned")


def test_at_the_planned_limit_the_job_takes_no_item_and_gives_the_limit_as_the_reason(
    store: InMemoryRoadmapStore,
) -> None:
    _seed_planned(store, 2)
    ready = _seed(store, priority="P2-Medium")

    selection = _select(store, *DEFAULT_ROADMAP_STAGE_FILTER, planned_limit=2)

    assert selection.selected == ()
    assert _reasons(selection) == {
        ready: MESSAGES.roadmap.stage_left_planned_limit.format(
            count=2, limit=2, priorities="P0-Critical or P1-High"
        )
    }
    assert "roadmap.stage.planned_limit" in _reasons(selection)[ready]


def test_over_the_planned_limit_the_job_takes_no_item(store: InMemoryRoadmapStore) -> None:
    _seed_planned(store, 3)
    _seed(store, priority="P2-Medium")

    assert _select(store, *DEFAULT_ROADMAP_STAGE_FILTER, planned_limit=2).selected == ()


def test_under_the_planned_limit_the_job_takes_items_as_before(
    store: InMemoryRoadmapStore,
) -> None:
    _seed_planned(store, 1)
    first = _seed(store)
    second = _seed(store, "docs(k8s): fix a path", labels=("type/docs",))

    selection = _select(store, *DEFAULT_ROADMAP_STAGE_FILTER, planned_limit=2)

    assert _numbers(selection) == [first, second]
    assert selection.left_out == ()


def test_a_p0_item_and_a_p1_item_get_a_plan_at_the_planned_limit(
    store: InMemoryRoadmapStore,
) -> None:
    _seed_planned(store, 2)
    critical = _seed(store, "fix(roadmap): the job drops a label", priority="P0-Critical")
    high = _seed(store, "fix(roadmap): the job drops a comment", priority="P1-High")
    medium = _seed(store, "fix(roadmap): the job drops a branch", priority="P2-Medium")
    low = _seed(store, "fix(roadmap): the job drops a record", priority="P3-Low")

    selection = _select(store, *DEFAULT_ROADMAP_STAGE_FILTER, planned_limit=2)

    assert _numbers(selection) == [critical, high]
    assert set(_reasons(selection)) == {medium, low}


def test_the_planned_count_holds_only_open_planned_items(store: InMemoryRoadmapStore) -> None:
    _seed_planned(store, 1)
    _seed(store, "fix(roadmap): closed one", status="Planned", state=GitHubState.CLOSED)
    _seed(store, "fix(roadmap): staged one", status="Staged")
    ready = _seed(store)

    selection = _select(store, *DEFAULT_ROADMAP_STAGE_FILTER, planned_limit=2)

    assert _numbers(selection) == [ready]


def test_an_item_that_fails_another_rule_keeps_that_reason_at_the_planned_limit(
    store: InMemoryRoadmapStore,
) -> None:
    _seed_planned(store, 2)
    claimed = _seed(store, priority="P2-Medium", labels=(*BUG, "owner/human"))

    reason = _reasons(_select(store, *DEFAULT_ROADMAP_STAGE_FILTER, planned_limit=2))[claimed]

    assert reason == "It is claimed by human."


def test_open_recorded_blocker_leaves_item_out(store: InMemoryRoadmapStore) -> None:
    """An item whose record names an open blocker waits for it, and the reason names the blocker
    (#3418)."""
    blocker = _seed(store, status="Planned")
    number = _seed(store)
    item = store.item(number)
    assert item is not None
    store.set_marks(item, {RefineRecordKey.BLOCKED_BY: str(blocker)})

    selection = _select(store)

    assert number not in _numbers(selection)
    assert f"#{blocker}" in _reasons(selection)[number]


def test_closed_recorded_blocker_does_not_leave_item_out(store: InMemoryRoadmapStore) -> None:
    """A closed blocker no longer holds the item back, so the job may stage it (#3418)."""
    blocker = _seed(store, status="Done", state=GitHubState.CLOSED)
    number = _seed(store)
    item = store.item(number)
    assert item is not None
    store.set_marks(item, {RefineRecordKey.BLOCKED_BY: str(blocker)})

    selection = _select(store)

    assert _numbers(selection) == [number]


def test_each_left_out_item_carries_the_kind_of_its_reason(store: InMemoryRoadmapStore) -> None:
    """The kind is a bounded name of the rule that left the item out, for the metric label and
    the log line of the Service (#4521)."""
    untyped = _seed(store, "security(roadmap): the job drops a comment")
    held = _seed(store, "fix(roadmap): the job drops a label")
    split = _seed(store, labels=(*BUG, "needs-split"))

    def holder(issue: int, _branch: str) -> str | None:
        return "The branch holds it." if issue == held else None

    selection = _select(store, holder_of=holder)

    assert {left.number: left.kind for left in selection.left_out} == {
        untyped: "title_type",
        held: "held",
        split: "needs_split",
    }


def test_a_named_issue_that_is_closed_or_no_item_carries_its_kind(
    store: InMemoryRoadmapStore,
) -> None:
    closed = _seed(store, state=GitHubState.CLOSED)

    kinds = [left.kind for number in (closed, 99) for left in _select(store, item=number).left_out]

    assert kinds == ["closed", "not_item"]


def test_named_items_reads_the_open_issues_only(
    store: InMemoryRoadmapStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The selection reads the open listing, so it converts no closed issue (#11959)."""
    later = _seed(store, "fix(roadmap): the job drops a comment", priority="P2-Medium")
    urgent = _seed(store, "feat(roadmap): the tracker", priority="P0-Critical")
    low = _seed(store, "docs(k8s): fix a path", priority="P2-Medium", labels=("type/docs",))
    closed = _seed(store, state=GitHubState.CLOSED)
    _seed(store, priority="P0-Critical", state=GitHubState.CLOSED)

    def refuse() -> list[Item]:
        raise AssertionError("The stage selection reads store.items()")

    monkeypatch.setattr(store, "items", refuse)

    numbers = [item.number for item in named_items(store, StageFilter({}))]

    assert numbers == [urgent, later, low]
    assert closed not in numbers


class _StubIntakeModel:
    """An intake model stub whose triage call gives the summary of a long title."""

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [[1.0, 0.0] for _ in texts]

    def propose(self, _request: ProposalRequest) -> ModelProposal:
        publish_fallback_count(0)
        return ModelProposal(
            shared_change="",
            duplicate_of=None,
            duplicate_reason="unique",
            related_to=None,
            related_reason="",
            type="type/bug",
            type_reason="bug report",
            priority="P2-Medium",
            priority_reason="normal",
            value="Medium",
            value_reason="normal",
            effort="Low",
            effort_reason="small",
            title_summary="short summary",
        )


def test_one_sweep_gives_an_untyped_item_a_title_that_the_stage_job_takes(
    store: InMemoryRoadmapStore,
) -> None:
    """After one `retitle` sweep and one intake sweep, an item titled as the reproduction steps
    has the `fix` type and the job takes it (#12357)."""
    store.seed_file(
        CONST_ROADMAP_LABELS_PATH,
        (REPO_ROOT / CONST_ROADMAP_LABELS_PATH).read_text(encoding="utf-8"),
    )
    number = _seed(
        store,
        "The effects table shows an issue number as 7,001",
        body="### Problem Description\n\nThe effects table shows 7,001.",
    )

    run_retitle_step(store, repo=REPO)
    plan = plan_intake(
        store, repo=REPO, model=_StubIntakeModel(), now=datetime(2026, 12, 5, 12, 0, tzinfo=UTC)
    )
    apply_intake(store, plan, repo=REPO)
    selection = _select(store)

    item = store.item(number)
    assert item is not None
    assert item.title == "fix: the effects table shows an issue number as 7,001"
    assert [target.item.number for target in selection.selected] == [number]
    assert selection.selected[0].type_ == "fix"
    assert _reasons(selection).get(number) != "title_type"
