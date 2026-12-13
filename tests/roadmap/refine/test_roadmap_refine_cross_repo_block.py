"""A suspected block that names an open issue of another `service.repos` repository records that
issue as a blocker and asks no owner question (#9123). Only the close of that issue ends the wait,
and a change of a path that the wait text cites but that is not the block ends nothing."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from tests.support.fakes.model import ModelFake

import pytest

from devops_cli.roadmap.refine.refine import RefinementProposal, plan_refine
from devops_cli.roadmap.stores.store import (
    CloseReason,
    OwnerQuestionRecordKey,
    RefineRecordKey,
    install_roadmap_store,
    reset_roadmap_store,
)
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.roadmap_refine import (
    READY,
    REPO,
    proposal_calls,
    refine_comment_at,
    refine_round,
    require_item,
    seed_item,
)

pytestmark = pytest.mark.usefixtures("keyring_store")

# A repository that `service.repos` names, as the issue's evidence names `dan-petty/homelab`.
SERVICE_OTHER = "dan-petty/homelab"

# A repository that `service.repos` does not name, so its store must never be opened.
OUTSIDE_REPO = "acme/other"


def _suspected_close(reference: str) -> RefinementProposal:
    """A complete proposal whose suspected block is the close of `reference`, which the wait text
    cites with the path `CONTEXT.md` (#9123)."""
    return READY.model_copy(
        update={"suspected_block": f"The close of {reference} adds the metric to CONTEXT.md"}
    )


def _seed_cross_repo(
    store: InMemoryRoadmapStore,
    monkeypatch: pytest.MonkeyPatch,
    *,
    is_open: bool = True,
) -> tuple[InMemoryRoadmapStore, int, list[str]]:
    """`store` on a private repository, and the store of `SERVICE_OTHER` with one item, open
    unless `is_open` is false. `service.repos` names both repositories. The opener answers with the
    store of each named repository, and it lists the name of any other repository and raises."""
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_REPOS", f'["{REPO}", "{SERVICE_OTHER}"]')
    other = InMemoryRoadmapStore(repo=SERVICE_OTHER)
    other.seed_visibility(is_private=True)
    other_issue = seed_item(other, "In Progress", "P1-High")
    if not is_open:
        other.as_actor("alice").close_by_hand(other_issue, CloseReason.COMPLETED)
    opened: list[str] = []

    def opener(repo_name: str, **_kwargs: Any) -> Any:
        if repo_name == SERVICE_OTHER:
            return other
        if repo_name == REPO:
            return store
        opened.append(repo_name)
        raise AssertionError(f"unexpected store access for {repo_name}")

    store.seed_visibility(is_private=True)
    install_roadmap_store(opener)
    return other, other_issue, opened


def test_open_service_repository_issue_in_a_suspected_block_records_a_blocker_and_asks_no_question(
    git_repo: Path,
    store: InMemoryRoadmapStore,
    model_fake: ModelFake,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The round records the open issue of the other repository and writes no owner question. The
    next selection pass writes the references of the wait text, which holds the issue and the
    path that the text cites."""
    _, other_issue, _opened = _seed_cross_repo(store, monkeypatch)
    number = seed_item(store, "New", "P1-High")
    model_fake.answer(_suspected_close(f"{SERVICE_OTHER}#{other_issue}"))
    try:
        refine_round(store, git_repo)
        record = require_item(store, number).job_record
        refine_round(store, git_repo)
        refs = require_item(store, number).job_record.get(RefineRecordKey.WAIT_REFS)
    finally:
        reset_roadmap_store()

    assert (
        record.get(RefineRecordKey.NEXT_STEP),
        record.get(RefineRecordKey.BLOCKED_BY),
        record.get(OwnerQuestionRecordKey.HASH),
        refs,
    ) == (
        "blocked",
        f"{SERVICE_OTHER}#{other_issue}",
        None,
        f"{SERVICE_OTHER}#{other_issue},CONTEXT.md",
    )


def test_a_change_of_a_cited_path_does_not_wake_a_cross_repository_block(
    git_repo: Path,
    store: InMemoryRoadmapStore,
    model_fake: ModelFake,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A commit that changes `CONTEXT.md`, which the wait text cites and the block is not, gives
    the item no new look and costs no model call."""
    _, other_issue, _opened = _seed_cross_repo(store, monkeypatch)
    number = seed_item(store, "New", "P1-High")
    model_fake.answer(_suspected_close(f"{SERVICE_OTHER}#{other_issue}"))
    try:
        refine_round(store, git_repo)
        store.seed_commit("CONTEXT.md", at=refine_comment_at(store, number) + timedelta(minutes=5))
        calls = len(proposal_calls(model_fake))

        plan = plan_refine(store, repo=REPO, source=git_repo)
    finally:
        reset_roadmap_store()

    assert (
        [(w.item.number, w.step.value) for w in plan.waiting_items],
        [r.item.number for r in plan.refined_items],
        len(proposal_calls(model_fake)) - calls,
    ) == ([(number, "blocked")], [], 0)


def test_the_close_of_the_recorded_blocker_wakes_the_item(
    git_repo: Path,
    store: InMemoryRoadmapStore,
    model_fake: ModelFake,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The recorded issue of the other repository is the only end of the wait: its close gives the
    item its next round, which repeats the proposal of the round before."""
    other, other_issue, _opened = _seed_cross_repo(store, monkeypatch)
    number = seed_item(store, "New", "P1-High")
    model_fake.answer(_suspected_close(f"{SERVICE_OTHER}#{other_issue}"))
    try:
        refine_round(store, git_repo)
        other.as_actor("alice").close_by_hand(other_issue, CloseReason.COMPLETED)

        plan = plan_refine(store, repo=REPO, source=git_repo)
    finally:
        reset_roadmap_store()

    assert [r.item.number for r in plan.refined_items] == [number]


def test_a_closed_issue_of_a_service_repository_keeps_the_person_step(
    git_repo: Path,
    store: InMemoryRoadmapStore,
    model_fake: ModelFake,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A closed issue holds nothing back, so the block keeps the `person` step of today (#9123)."""
    _, other_issue, _opened = _seed_cross_repo(store, monkeypatch, is_open=False)
    number = seed_item(store, "New", "P1-High")
    model_fake.answer(_suspected_close(f"{SERVICE_OTHER}#{other_issue}"))
    try:
        refine_round(store, git_repo)
        record = require_item(store, number).job_record
    finally:
        reset_roadmap_store()

    assert (
        record.get(RefineRecordKey.NEXT_STEP),
        record.get(RefineRecordKey.BLOCKED_BY),
    ) == ("person", None)


def test_a_repository_outside_service_repos_keeps_the_person_step_and_sends_no_request(
    git_repo: Path,
    store: InMemoryRoadmapStore,
    model_fake: ModelFake,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A reference to a repository that `service.repos` does not name records no blocker and opens
    no store."""
    _, _, opened = _seed_cross_repo(store, monkeypatch)
    number = seed_item(store, "New", "P1-High")
    model_fake.answer(_suspected_close(f"{OUTSIDE_REPO}#9"))
    try:
        refine_round(store, git_repo)
        record = require_item(store, number).job_record
    finally:
        reset_roadmap_store()

    assert (
        record.get(RefineRecordKey.NEXT_STEP),
        record.get(RefineRecordKey.BLOCKED_BY),
        opened,
    ) == ("person", None, [])
