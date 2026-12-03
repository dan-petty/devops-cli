"""The one tracker test of an Item, which the refine and the stage jobs share (#3703)."""

from __future__ import annotations

import pytest

from devops_cli.config.defaults import (
    DEFAULT_ROADMAP_STAGE_FILTER,
    DEFAULT_ROADMAP_STAGE_PLANNED_LIMIT,
)
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.planned import PlannedChanges
from devops_cli.roadmap.stage.stage import parse_filters, select_stageable
from devops_cli.roadmap.stores.store import Item, ItemField
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore

BUG = ("type/bug",)
NO_PLANS = PlannedChanges("main", {}, {})


def _no_holder(_issue: int, _branch: str) -> str | None:
    return None


def _item(*, labels: tuple[str, ...] = BUG, sub_issues: int = 0, completed: int = 0) -> Item:
    return Item(
        number=1,
        title="feat(roadmap): the tracker",
        url="https://example.com/issues/1",
        labels=labels,
        sub_issues=sub_issues,
        sub_issues_completed=completed,
    )


@pytest.mark.parametrize(
    ("labels", "sub_issues", "completed", "tracker"),
    [
        (("type/epic",), 0, 0, True),
        (BUG, 2, 0, True),
        (BUG, 2, 1, True),
        (("type/epic",), 3, 0, True),
        (("type/epic",), 1, 1, True),
        (BUG, 1, 1, False),
        (BUG, 0, 0, False),
    ],
    ids=[
        "epic-label",
        "open-sub-issues",
        "one-open-one-closed",
        "epic-with-sub-issues",
        "epic-with-only-closed",
        "only-closed",
        "plain",
    ],
)
def test_is_tracker_is_true_for_open_sub_issues_and_for_the_epic_label(
    labels: tuple[str, ...], sub_issues: int, completed: int, tracker: bool
) -> None:
    assert _item(labels=labels, sub_issues=sub_issues, completed=completed).is_tracker is tracker


@pytest.mark.parametrize(
    ("labels", "sub_issues", "completed", "parent"),
    [
        (BUG, 2, 1, True),
        (BUG, 1, 1, True),
        (("type/epic",), 0, 0, True),
        (BUG, 0, 0, False),
    ],
    ids=["open-and-closed", "only-closed", "epic-label", "plain"],
)
def test_is_parent_counts_closed_sub_issues(
    labels: tuple[str, ...], sub_issues: int, completed: int, parent: bool
) -> None:
    """The dependency rule reads the total: a parent with only closed sub-issues is a parent."""
    assert _item(labels=labels, sub_issues=sub_issues, completed=completed).is_parent is parent


def _seed(store: InMemoryRoadmapStore, title: str, *, sub_issues: int = 0, closed: int = 0) -> int:
    return store.seed_issue(
        title,
        labels=BUG,
        fields={ItemField.STATUS: "Ready", ItemField.PRIORITY: "P1-High"},
        author_association="OWNER",
        sub_issues=sub_issues,
        sub_issues_closed=closed,
    )


def test_the_stage_job_leaves_a_tracker_out_with_the_shared_test() -> None:
    """`_tracker` reads `Item.is_tracker`: a tracker gets the stage text and a plain item none."""
    store = InMemoryRoadmapStore()
    tracker = _seed(store, "feat(roadmap): the tracker", sub_issues=2)
    plain = _seed(store, "fix(roadmap): a plain bug")

    selection = select_stageable(
        store,
        filters=parse_filters(DEFAULT_ROADMAP_STAGE_FILTER),
        holder_of=_no_holder,
        planned=NO_PLANS,
        limit=3,
        planned_limit=DEFAULT_ROADMAP_STAGE_PLANNED_LIMIT,
    )

    assert [target.item.number for target in selection.selected] == [plain]
    assert {left.number: left.reason for left in selection.left_out}[tracker] == (
        MESSAGES.roadmap.stage_left_tracker
    )


def test_the_stage_job_takes_a_parent_whose_sub_issues_are_all_closed() -> None:
    """#8218: a parent with one closed sub-issue is a leaf, and a parent with one open and one
    closed sub-issue is still a tracker."""
    store = InMemoryRoadmapStore()
    done = _seed(store, "fix(roadmap): a parent of a closed sub-issue", sub_issues=1, closed=1)
    open_one = _seed(store, "feat(roadmap): a parent of two", sub_issues=2, closed=1)

    selection = select_stageable(
        store,
        filters=parse_filters(DEFAULT_ROADMAP_STAGE_FILTER),
        holder_of=_no_holder,
        planned=NO_PLANS,
        limit=3,
        planned_limit=DEFAULT_ROADMAP_STAGE_PLANNED_LIMIT,
    )

    assert [target.item.number for target in selection.selected] == [done]
    assert {left.number: left.reason for left in selection.left_out}[open_one] == (
        MESSAGES.roadmap.stage_left_tracker
    )
