"""Tests for reading blocker state from the open listing (#6553).

A refine round, stage, and implement must decide whether recorded blockers or dependencies
are open from the open listing without calling `store.item` for each blocker.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

from devops_cli.lang import MESSAGES
from devops_cli.roadmap.dependencies import BlockerReads, open_dependency, open_issue_dependencies
from devops_cli.roadmap.refine.refine import (
    DependencyGraph,
    plan_refine,
    refine_left_out,
)
from devops_cli.roadmap.stage.stage_verify import Verification
from devops_cli.roadmap.stores.store import (
    CloseReason,
    GitHubState,
    Item,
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
    refine_round,
    seed_item,
    seed_with_body,
)

if TYPE_CHECKING:
    from tests.support.fakes.model import ModelFake

pytestmark = pytest.mark.usefixtures("keyring_store")


def test_refine_round_makes_no_item_reads_for_recorded_blockers(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    """A refine round over blocked items whose `refine.blocked_by` records blocker numbers
    decides from the open listing and makes no `store.item` read for a blocker number."""
    store.seed_visibility(is_private=True)
    blocker = seed_item(store, "In Progress", "P1-High")
    blocked = seed_item(store, "New", "P1-High")
    model_fake.answer(blocked_by_issue(blocker))
    refine_round(store, git_repo)

    store.reads.clear()
    waiting = plan_refine(store, repo=REPO, source=git_repo)

    assert [(w.item.number, w.step) for w in waiting.waiting_items] == [(blocked, "blocked")]
    assert store.reads.count("item") == 0


def test_open_issue_dependencies_takes_open_numbers_and_makes_no_item_reads(
    store: InMemoryRoadmapStore,
) -> None:
    """`open_issue_dependencies` takes the open item numbers of the listing and makes no
    `store.item` read for a dependency number."""
    blocker = seed_item(store, "In Progress", "P1-High")
    item_num = seed_item(store, "New", "P1-High")
    item = store.item(item_num)
    assert item is not None
    open_items = store.open_items()
    open_numbers = {it.number for it in open_items if it.state is GitHubState.OPEN}

    store.reads.clear()
    reason = open_issue_dependencies(item, [blocker], open_numbers, open_items)

    assert reason == MESSAGES.roadmap.stage_left_dependency.format(issues=f"#{blocker}")
    assert store.reads.count("item") == 0


def test_open_issue_with_no_priority_label_is_no_blocker_and_makes_no_item_reads(
    git_repo: Path, store: InMemoryRoadmapStore
) -> None:
    """A recorded blocker number that the open listing does not hold gives no blocker,
    even when its issue is open, and makes no `store.item` read for it."""
    store.seed_visibility(is_private=True)
    non_item_issue = store.seed_issue("fix(docs): no priority", state=GitHubState.OPEN)
    blocked = seed_item(store, "New", "P1-High")
    item = store.item(blocked)
    assert item is not None
    store.set_marks(
        item,
        {RefineRecordKey.NEXT_STEP: "blocked", RefineRecordKey.BLOCKED_BY: str(non_item_issue)},
    )
    # Refresh item after setting marks
    item = store.item(blocked)
    assert item is not None

    store.reads.clear()
    reason = refine_left_out(store, item)

    assert reason is None or "blocked" not in reason
    assert store.reads.count("item") == 0


# ── A blocker of another `service.repos` repository (#6519) ───────────────────────────────

INFRA = "dan-petty/infra"


def _infra_store(number: int) -> InMemoryRoadmapStore:
    """A store of `dan-petty/infra` with one open item numbered `number`."""
    other = InMemoryRoadmapStore(repo=INFRA)
    other.seed_visibility(is_private=True)
    while len(other.issues()) < number - 1:
        other.seed_issue("Another item of the other repository")
    other.seed_issue("The cluster needs the node", fields={ItemField.PRIORITY: "P2-Medium"})
    return other


def _install_infra(other: InMemoryRoadmapStore, opened: list[str]) -> None:
    """Answer each store request for `dan-petty/infra` with `other`, and record each other one."""

    def fake_store(repo_name: str, **_kwargs: Any) -> Any:
        if repo_name == INFRA:
            return other
        opened.append(repo_name)
        raise AssertionError(f"unexpected store access for {repo_name}")

    install_roadmap_store(fake_store)


def _graph_of(items: list[Item]) -> Callable[[], DependencyGraph]:
    """The one dependency graph of the selection, built on its first call (#6516)."""
    return lambda: DependencyGraph.of(items)


def test_open_dependency_names_an_open_blocker_of_another_repository_until_it_closes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`open_dependency` gives a reason that names `dan-petty/infra#7` while that issue is open,
    and no reason after it closes (#6519)."""
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_REPOS", f'["{REPO}", "{INFRA}"]')
    other = _infra_store(7)
    _install_infra(other, [])
    store = InMemoryRoadmapStore(repo=REPO)
    number = seed_item(store, "New", "P1-High", body=f"### Dependencies\n\n{INFRA}#7\n")
    item = store.item(number)
    assert item is not None
    items = store.open_items()
    try:
        while_open = open_dependency(
            item, store, items, graph=_graph_of(items), reads=BlockerReads()
        )
        other.as_actor("alice").close_by_hand(7, CloseReason.COMPLETED)
        while_closed = open_dependency(
            item, store, items, graph=_graph_of(items), reads=BlockerReads()
        )
    finally:
        reset_roadmap_store()

    assert (while_open, while_closed) == (
        MESSAGES.roadmap.stage_left_dependency.format(issues=f"{INFRA}#7"),
        None,
    )


def test_open_dependency_sends_no_request_to_a_repository_outside_service_repos(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A Dependencies section that names `acme/other#9` gives no reason while `acme/other` is
    absent from `service.repos`, and the round sends no store request (#6519)."""
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_REPOS", f'["{REPO}"]')
    opened: list[str] = []
    _install_infra(InMemoryRoadmapStore(repo=INFRA), opened)
    store = InMemoryRoadmapStore(repo=REPO)
    number = seed_item(store, "New", "P1-High", body="### Dependencies\n\nacme/other#9\n")
    item = store.item(number)
    assert item is not None
    items = store.open_items()
    try:
        reason = open_dependency(item, store, items, graph=_graph_of(items), reads=BlockerReads())
    finally:
        reset_roadmap_store()

    assert (reason, opened) == (None, [])


def test_a_round_reads_a_blocker_of_another_repository_one_time(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch, model_fake: ModelFake
) -> None:
    """The body names `dan-petty/infra#7` on two lines under Dependencies, and the round reads
    that issue one time through the one cache of the selection (#6519)."""
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_REPOS", f'["{REPO}", "{INFRA}"]')
    other = _infra_store(7)
    _install_infra(other, [])
    store = InMemoryRoadmapStore(repo=REPO)
    try:
        number = seed_with_body(store, f"### Dependencies\n\n- {INFRA}#7\n- Dan-Petty/Infra#7\n")
        model_fake.answer(READY)
        refine_round(store, git_repo)
        other.as_actor("alice").close_by_hand(7, CloseReason.COMPLETED)
        del other.reads[:]
        model_fake.answer(READY, Verification(findings=[]))
        resumed = plan_refine(store, repo=REPO, source=git_repo)
    finally:
        reset_roadmap_store()

    assert ([r.item.number for r in resumed.refined_items], other.reads.count("item")) == (
        [number],
        1,
    )
