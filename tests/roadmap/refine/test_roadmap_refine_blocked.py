"""An item that waits on the issue that blocks it: refine sets no Ready until the last blocker
closes (#1335).
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

from devops_cli.config.constants import (
    CONST_ROADMAP_STATUS_READY,
)
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.body_hash import extract_section_and_outside
from devops_cli.roadmap.refine.refine import (
    apply_refine,
    plan_refine,
    refine_left_out,
)
from devops_cli.roadmap.stores.store import (
    CloseReason,
    ItemField,
    RefineRecordKey,
    install_roadmap_store,
    reset_roadmap_store,
)
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.roadmap_refine import (
    READY,
    REPO,
    blocked_by_issue,
    proposal_calls,
    refine_round,
    require_item,
    seed_item,
)

if TYPE_CHECKING:
    from tests.support.fakes.model import ModelFake

pytestmark = pytest.mark.usefixtures("keyring_store")


def test_closing_the_item_that_blocks_an_item_makes_it_eligible_again(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    """A blocked item waits while its blocker is open, and the round after the blocker closes
    refines it again with no reply and no body edit (#1758)."""
    store.seed_visibility(is_private=True)
    blocker = seed_item(store, "In Progress", "P1-High")
    blocked = seed_item(store, "New", "P1-High")
    model_fake.answer(blocked_by_issue(blocker))
    refine_round(store, git_repo)

    waiting = plan_refine(store, repo=REPO, source=git_repo)
    store.as_actor("alice").close_by_hand(blocker, CloseReason.COMPLETED)
    after_close = plan_refine(store, repo=REPO, source=git_repo)

    assert (
        [(w.item.number, w.step) for w in waiting.waiting_items],
        [r.item.number for r in after_close.refined_items],
    ) == ([(blocked, "blocked")], [blocked])


# ── An open dependency that the proposal names blocks the item (#3500) ────────────────────


@pytest.mark.parametrize("status", ["New", CONST_ROADMAP_STATUS_READY], ids=["new", "ready"])
def test_a_complete_proposal_with_an_open_dependency_blocks_its_item_and_sets_no_ready(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake, status: str
) -> None:
    """A proposal with no open question, no split and no suspected block, and one open
    dependency, gives the next step `blocked` with that number. The item stays New, or goes back
    to New from Ready, and its record holds the blocker (#3500)."""
    store.seed_visibility(is_private=True)
    blocker = seed_item(store, "In Progress", "P1-High")
    number = seed_item(store, status, "P1-High")
    model_fake.answer(blocked_by_issue(blocker))

    plan = plan_refine(store, repo=REPO, source=git_repo, item_number=number)
    apply_refine(store, plan)

    item = require_item(store, number)
    assert (
        [(r.is_ready, r.next_step, r.step_details, r.blocked_by) for r in plan.refined_items],
        item.status,
        item.job_record.get(RefineRecordKey.NEXT_STEP),
        item.job_record.get(RefineRecordKey.BLOCKED_BY),
    ) == ([(False, "blocked", (f"#{blocker}",), (blocker,))], "New", "blocked", str(blocker))


def test_a_complete_proposal_whose_dependency_is_closed_reaches_ready(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    """The same proposal with a closed dependency gives the next step `ready` and no blocker: a
    closed issue holds nothing back (#3500)."""
    store.seed_visibility(is_private=True)
    blocker = seed_item(store, "In Progress", "P1-High")
    store.as_actor("alice").close_by_hand(blocker, CloseReason.COMPLETED)
    number = seed_item(store, "New", "P1-High")
    model_fake.answer(blocked_by_issue(blocker))

    plan = refine_round(store, git_repo)

    item = require_item(store, number)
    assert (
        [(r.is_ready, r.next_step, r.blocked_by) for r in plan.refined_items],
        item.status,
        item.job_record.get(RefineRecordKey.BLOCKED_BY),
    ) == ([(True, "ready", ())], CONST_ROADMAP_STATUS_READY, None)


def test_a_blocked_item_reaches_ready_in_the_round_after_its_last_blocker_closes(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    """An item with two open dependencies waits on both. When the first closes, it waits on the
    second with no model call. The round after the second closes refines it again, and it reaches
    Ready (#3500)."""
    store.seed_visibility(is_private=True)
    first = seed_item(store, "In Progress", "P1-High")
    second = seed_item(store, "In Progress", "P1-High")
    number = seed_item(store, "New", "P1-High")
    model_fake.answer(READY.model_copy(update={"dependencies": [first, second]}))
    refine_round(store, git_repo)
    blocked = require_item(store, number)
    calls = len(proposal_calls(model_fake))

    store.as_actor("alice").close_by_hand(first, CloseReason.COMPLETED)
    waiting = plan_refine(store, repo=REPO, source=git_repo)
    store.as_actor("alice").close_by_hand(second, CloseReason.COMPLETED)
    after = refine_round(store, git_repo)

    assert (
        (blocked.status, blocked.job_record.get(RefineRecordKey.BLOCKED_BY)),
        [(w.item.number, w.step, w.details) for w in waiting.waiting_items],
        len(proposal_calls(model_fake)) - calls,
        [(r.item.number, r.next_step) for r in after.refined_items],
        require_item(store, number).status,
    ) == (
        ("New", f"{first},{second}"),
        [(number, "blocked", (f"#{second}",))],
        1,
        [(number, "ready")],
        CONST_ROADMAP_STATUS_READY,
    )


# ── An open tracker holds back no item (#6450) ───────────────────────────────────────────


def test_a_proposal_that_names_the_parent_tracker_of_its_item_reaches_ready(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    """The proposal names the open parent tracker of the item as its one dependency. The tracker
    closes only after the item, so it is no blocker: the next step is `ready`, the record holds no
    blocker, and the item is Ready (#6450)."""
    store.seed_visibility(is_private=True)
    tracker = seed_item(store, "In Progress", "P1-High")
    number = seed_item(store, "New", "P1-High")
    store.add_sub_issue(tracker, number)
    model_fake.answer(blocked_by_issue(tracker))

    plan = refine_round(store, git_repo)

    item = require_item(store, number)
    assert (
        [(r.item.number, r.next_step, r.blocked_by) for r in plan.refined_items],
        item.status,
        item.job_record.get(RefineRecordKey.BLOCKED_BY),
    ) == ([(number, "ready", ())], CONST_ROADMAP_STATUS_READY, None)


def test_a_proposal_that_names_another_tracker_waits_on_its_open_sub_issues(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    """The proposal names another open tracker with two open sub-issues: the item waits on the
    two sub-issues and not on the tracker, and the record holds their numbers (#6450)."""
    store.seed_visibility(is_private=True)
    tracker = seed_item(store, "In Progress", "P1-High")
    first = seed_item(store, "In Progress", "P1-High")
    second = seed_item(store, "In Progress", "P1-High")
    store.add_sub_issue(tracker, first)
    store.add_sub_issue(tracker, second)
    number = seed_item(store, "New", "P1-High")
    model_fake.answer(blocked_by_issue(tracker))

    plan = refine_round(store, git_repo)

    item = require_item(store, number)
    assert (
        [(r.next_step, r.step_details, r.blocked_by) for r in plan.refined_items],
        item.job_record.get(RefineRecordKey.BLOCKED_BY),
    ) == (
        [("blocked", (f"#{first}", f"#{second}"), (first, second))],
        f"{first},{second}",
    )


def test_a_tracker_above_a_closed_parent_holds_nothing_back(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    """The parent of the item is closed, and the open tracker above it holds that parent and one
    open sub-issue. The proposal names the tracker: it is an ancestor of the item, as the stage
    job reads it, so it holds nothing back and refine sets the item Ready (#6450)."""
    store.seed_visibility(is_private=True)
    tracker = seed_item(store, "In Progress", "P1-High")
    sibling = seed_item(store, "In Progress", "P1-High")
    parent = seed_item(store, "In Progress", "P1-High")
    number = seed_item(store, "New", "P1-High")
    store.add_sub_issue(tracker, sibling)
    store.add_sub_issue(tracker, parent)
    store.add_sub_issue(parent, number)
    store.as_actor("alice").close_by_hand(parent, CloseReason.COMPLETED)
    model_fake.answer(blocked_by_issue(tracker))

    plan = refine_round(store, git_repo)

    assert (
        [(r.item.number, r.next_step, r.blocked_by) for r in plan.refined_items],
        require_item(store, number).status,
    ) == ([(number, "ready", ())], CONST_ROADMAP_STATUS_READY)


def test_a_recorded_wait_on_the_parent_tracker_ends_in_the_next_round(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    """An earlier round recorded the item as blocked on an open issue, and the issue is now the
    parent tracker of the item. The wait is over: explain names no wait, and the next round refines
    the item and sets it Ready (#6450)."""
    store.seed_visibility(is_private=True)
    tracker = seed_item(store, "In Progress", "P1-High")
    number = seed_item(store, "New", "P1-High")
    model_fake.answer(blocked_by_issue(tracker), blocked_by_issue(tracker))
    refine_round(store, git_repo)
    store.add_sub_issue(tracker, number)

    explained = refine_left_out(store, require_item(store, number))
    after = refine_round(store, git_repo)

    assert (
        explained,
        [(r.item.number, r.next_step) for r in after.refined_items],
        require_item(store, number).status,
    ) == (None, [(number, "ready")], CONST_ROADMAP_STATUS_READY)


def test_a_recorded_wait_on_another_tracker_names_its_open_sub_issues(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    """An earlier round recorded the item as blocked on an open issue, and the issue is now a
    tracker with two open sub-issues. The item waits on the two sub-issues with no model call, and
    explain names them (#6450)."""
    store.seed_visibility(is_private=True)
    tracker = seed_item(store, "In Progress", "P1-High")
    number = seed_item(store, "New", "P1-High")
    model_fake.answer(blocked_by_issue(tracker))
    refine_round(store, git_repo)
    first = seed_item(store, "In Progress", "P1-High")
    second = seed_item(store, "In Progress", "P1-High")
    store.add_sub_issue(tracker, first)
    store.add_sub_issue(tracker, second)
    calls = model_fake.call_count

    plan = plan_refine(store, repo=REPO, source=git_repo)

    blocked = f"#{first}, #{second}"
    assert (
        [(w.step, w.details) for w in plan.waiting_items if w.item.number == number],
        len(proposal_calls(model_fake)) - calls,
        refine_left_out(store, require_item(store, number)),
    ) == (
        [("blocked", (f"#{first}", f"#{second}"))],
        0,
        MESSAGES.roadmap.refine_left_waits["blocked"].format(details=blocked),
    )


# ── A dependency that the body names by its title (#4803) ─────────────────────────────────

_DEPENDENCY_TITLE = "feat(roadmap): keep schedules, intake and ledgers in Valkey"


@pytest.mark.parametrize("copied", [False, True], ids=["one-issue", "outside-copy"])
@pytest.mark.parametrize(
    ("closed", "step"), [(False, "blocked"), (True, "ready")], ids=["open", "closed"]
)
def test_an_issue_that_the_body_names_by_its_quoted_title_is_a_dependency(
    git_repo: Path,
    store: InMemoryRoadmapStore,
    model_fake: ModelFake,
    closed: bool,
    step: str,
    copied: bool,
) -> None:
    """The Dependencies section of the body names an issue by its quoted title, and the proposal
    names no dependency. Refine records the issue in the Dependencies part of its section. An open
    issue blocks the item, and a closed one holds nothing back (#4803). An open issue of an outside
    account with the same title changes neither (#11483)."""
    store.seed_visibility(is_private=True)
    dependency = seed_item(store, "In Progress", "P1-High", title=_DEPENDENCY_TITLE)
    if closed:
        store.as_actor("alice").close_by_hand(dependency, CloseReason.COMPLETED)
    if copied:
        store.seed_issue(
            _DEPENDENCY_TITLE,
            body="Body",
            fields={ItemField.STATUS: "In Progress", ItemField.PRIORITY: "P1-High"},
            author_association="NONE",
            author_login="someone",
        )
    body = f'### Dependencies\n\n- "{_DEPENDENCY_TITLE}".\n'
    number = seed_item(store, "New", "P1-High", body=body)
    model_fake.answer(READY)

    plan = refine_round(store, git_repo)

    _, section = extract_section_and_outside(store.read_issue_body(number))
    assert (
        [(r.next_step, r.blocked_by) for r in plan.refined_items],
        f"### Dependencies\n#{dependency}" in section,
    ) == ([(step, () if closed else (dependency,))], True)


# ── A dependency that the body names by its number (#12353) ───────────────────────────────


@pytest.mark.parametrize(
    ("closed", "step"), [(False, "blocked"), (True, "ready")], ids=["open", "closed"]
)
def test_an_issue_that_the_body_names_by_its_number_is_a_dependency(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake, closed: bool, step: str
) -> None:
    """The Dependencies section of the body names an issue as `#N`, and the proposal names no
    dependency. Refine records the issue in the Dependencies part of its section. An open issue
    blocks the item, and a closed one holds nothing back. A number that no Item has is left out
    (#12353)."""
    store.seed_visibility(is_private=True)
    dependency = seed_item(store, "In Progress", "P1-High")
    if closed:
        store.as_actor("alice").close_by_hand(dependency, CloseReason.COMPLETED)
    body = f"### Dependencies\n\nStart this item after #{dependency}. It also waits for #9999.\n"
    number = seed_item(store, "New", "P1-High", body=body)
    model_fake.answer(READY)

    plan = refine_round(store, git_repo)

    _, section = extract_section_and_outside(store.read_issue_body(number))
    assert (
        [(r.next_step, r.blocked_by) for r in plan.refined_items],
        f"### Dependencies\n#{dependency}\n" in section,
    ) == ([(step, () if closed else (dependency,))], True)


def test_the_numbers_of_the_body_follow_the_numbers_of_the_proposal_one_time_each(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    """The section names an issue that the proposal names too, and another one two times. The
    section of refine lists the dependency of the proposal first, and each issue one time
    (#12353)."""
    store.seed_visibility(is_private=True)
    of_the_body, of_both = (seed_item(store, "In Progress", "P1-High") for _ in range(2))
    body = f"### Dependencies\n\n#{of_the_body}, #{of_both}. Start after #{of_the_body}.\n"
    number = seed_item(store, "New", "P1-High", body=body)
    model_fake.answer(blocked_by_issue(of_both))

    refine_round(store, git_repo)

    _, section = extract_section_and_outside(store.read_issue_body(number))
    assert f"### Dependencies\n#{of_both}, #{of_the_body}\n" in section


def test_a_dependency_of_an_earlier_section_of_refine_does_not_stay(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    """A dependency that only the model named stands in the section of refine. When a person
    replies and the new proposal names none, the item is free: that section is no text of a person
    (#12353)."""
    store.seed_visibility(is_private=True)
    blocker = seed_item(store, "In Progress", "P1-High")
    number = seed_item(store, "New", "P1-High", body="A body with no Dependencies section.")
    model_fake.answer(blocked_by_issue(blocker))
    refine_round(store, git_repo)
    store.as_actor("alice").comment(number, f"This item does not need #{blocker}.")
    model_fake.answer(READY)

    plan = refine_round(store, git_repo)

    assert [(r.item.number, r.next_step) for r in plan.refined_items] == [(number, "ready")]


# ── A blocker of another `service.repos` repository blocks the item (#6519) ────────────────

INFRA = "dan-petty/infra"


@pytest.fixture
def infra_store(monkeypatch: pytest.MonkeyPatch) -> Iterator[InMemoryRoadmapStore]:
    """A store of `dan-petty/infra` with the open item `dan-petty/infra#7`, which each store
    request of the round answers (#6519)."""
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_REPOS", f'["{REPO}", "{INFRA}"]')
    other = InMemoryRoadmapStore(repo=INFRA)
    other.seed_visibility(is_private=True)
    for _ in range(6):
        other.seed_issue("Another item of the other repository")
    other.seed_issue("The cluster needs the node", fields={ItemField.PRIORITY: "P2-Medium"})

    def fake_store(repo_name: str, **_kwargs: Any) -> Any:
        assert repo_name == INFRA
        return other

    install_roadmap_store(fake_store)
    yield other
    reset_roadmap_store()


def test_a_complete_proposal_whose_body_names_an_open_blocker_of_another_repository_is_blocked(
    git_repo: Path,
    store: InMemoryRoadmapStore,
    model_fake: ModelFake,
    infra_store: InMemoryRoadmapStore,
) -> None:
    """The proposal names no dependency and the body names `dan-petty/infra#7` under Dependencies:
    the next step is `blocked` and not `person`, and the record holds `dan-petty/infra#7`. The
    round before that issue closes keeps the item waiting with no model call, and the round after
    it closes refines the item again (#6519)."""
    store.seed_visibility(is_private=True)
    number = store.seed_issue(
        "fix(roadmap): hold the item",
        body=f"### Dependencies\n\n{INFRA}#7\n",
        fields={ItemField.STATUS: "New", ItemField.PRIORITY: "P1-High"},
    )
    model_fake.answer(READY)
    plan = refine_round(store, git_repo)

    refined = next(r for r in plan.refined_items if r.item.number == number)
    item = require_item(store, number)
    while_open = (
        refined.next_step,
        refined.blocked_by,
        item.job_record.get(RefineRecordKey.NEXT_STEP),
        item.job_record.get(RefineRecordKey.BLOCKED_BY),
    )
    calls = model_fake.call_count
    waiting = plan_refine(store, repo=REPO, source=git_repo)
    waiting_calls = model_fake.call_count - calls

    infra_store.as_actor("alice").close_by_hand(7, CloseReason.COMPLETED)
    model_fake.answer(READY)
    resumed = plan_refine(store, repo=REPO, source=git_repo)

    assert while_open == ("blocked", (f"{INFRA}#7",), "blocked", f"{INFRA}#7")
    # The details are the report's text, and the sanitizer shows a path-like token as code.
    assert refined.step_details == (f"`{INFRA}#7`",)
    assert (
        [(w.item.number, w.step, w.details) for w in waiting.waiting_items],
        waiting_calls,
        [r.item.number for r in resumed.refined_items],
    ) == ([(number, "blocked", (f"{INFRA}#7",))], 0, [number])


@pytest.mark.parametrize("same_title", [False, True], ids=["no-local-issue", "local-issue"])
def test_a_title_beside_a_reference_of_another_repository_adds_no_wait(
    git_repo: Path,
    store: InMemoryRoadmapStore,
    model_fake: ModelFake,
    infra_store: InMemoryRoadmapStore,
    same_title: bool,
) -> None:
    """The body names `dan-petty/infra#7` with a title beside it. The round has no job failure, and
    the item waits for `dan-petty/infra#7` only, also when an open issue of this repository has
    that title (#11554)."""
    store.seed_visibility(is_private=True)
    if same_title:
        seed_item(store, "In Progress", "P1-High", title=_DEPENDENCY_TITLE)
    body = f'### Dependencies\n\n- {INFRA}#7 "{_DEPENDENCY_TITLE}".\n'
    number = seed_item(store, "New", "P1-High", body=body)
    model_fake.answer(READY)

    plan = refine_round(store, git_repo)

    record = require_item(store, number).job_record
    assert (
        [(r.item.number, r.next_step, r.blocked_by) for r in plan.refined_items],
        record.get(RefineRecordKey.FAILED_CHECK),
    ) == ([(number, "blocked", (f"{INFRA}#7",))], None)
