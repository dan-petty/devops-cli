"""Release and deploy waits in `suspected_block`: live release comments end the wait without
asking a person, while unlive named issues wait without an owner question (#8454)."""

from __future__ import annotations

import json
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from tests.support.fakes.model import ModelFake
import pytest
import time_machine

from devops_cli.roadmap.refine.refine import (
    plan_refine,
)
from devops_cli.roadmap.release_comments import live_body, released_body
from devops_cli.roadmap.release_feed import ReleaseInfo
from devops_cli.roadmap.stores.store import (
    CloseReason,
    OwnerQuestionRecordKey,
    RefineRecordKey,
)
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.roadmap_refine import (
    READY,
    REPO,
    proposal_calls,
    refine_round,
    require_item,
    seed_item,
)

pytestmark = pytest.mark.usefixtures("keyring_store")


def _release(tag: str, published_at: datetime) -> ReleaseInfo:
    return ReleaseInfo(
        tag=tag,
        url=f"https://github.com/{REPO}/releases/tag/{tag}",
        published_at=published_at,
        draft=False,
        prerelease=False,
        body="",
    )


def _seed_live_closed_issue(store: InMemoryRoadmapStore, tag: str, at: datetime) -> int:
    number = seed_item(store, "In Progress", "P1-High")
    store.as_actor("alice").close_by_hand(number, CloseReason.COMPLETED)
    rel = _release(tag, at)
    store.comment(number, released_body(rel))
    store.comment(number, live_body(rel, at))
    return number


def test_live_comment_older_than_refine_ends_wait_without_owner_question(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    """When a refine round runs on an item whose suspected block names #N, and #N is closed with
    a `Live since` comment older than refine's last comment, no owner question posts and the job
    record names the release tag of #N (#8454)."""
    store.seed_visibility(is_private=True)
    with time_machine.travel(datetime(2026, 11, 29, 16, 50, tzinfo=UTC), tick=False) as clock:
        named = _seed_live_closed_issue(
            store, "v0.248.0", datetime(2026, 11, 29, 16, 50, tzinfo=UTC)
        )
        clock.move_to(datetime(2026, 11, 29, 17, 52, tzinfo=UTC))
        number = seed_item(store, "New", "P1-High")
        proposal = READY.model_copy(
            update={"suspected_block": f"A deployment that holds the change of #{named}."}
        )
        model_fake.answer(proposal)
        refine_round(store, git_repo)

    updated = require_item(store, number)
    assert updated.job_record.get(OwnerQuestionRecordKey.HASH) is None
    assert updated.job_record.get(RefineRecordKey.RELEASE_TAG) == "v0.248.0"
    assert updated.job_record.get(RefineRecordKey.NEXT_STEP) == "ready"
    assert updated.status == "Ready"


def test_open_or_unlive_named_issue_waits_without_owner_question(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    """When #N is open or closed with no `Live since` comment, refine posts no owner question,
    records #N as the cause of the wait, and keeps waiting on subsequent rounds (#8454)."""
    store.seed_visibility(is_private=True)
    open_issue = seed_item(store, "In Progress", "P1-High")
    unlive_closed = seed_item(store, "In Progress", "P1-High")
    store.as_actor("alice").close_by_hand(unlive_closed, CloseReason.COMPLETED)
    store.comment(
        unlive_closed,
        released_body(_release("v0.249.0", datetime(2026, 12, 1, 10, 0, tzinfo=UTC))),
    )

    first = seed_item(store, "New", "P1-High")
    second = seed_item(store, "New", "P1-High")
    model_fake.answer(READY.model_copy(update={"suspected_block": f"Waiting for #{open_issue}."}))
    model_fake.answer(
        READY.model_copy(update={"suspected_block": f"Deployment of #{unlive_closed}."})
    )
    refine_round(store, git_repo)

    item_first = require_item(store, first)
    item_second = require_item(store, second)
    assert item_first.job_record.get(OwnerQuestionRecordKey.HASH) is None
    assert item_first.job_record.get(RefineRecordKey.BLOCKED_BY) == str(open_issue)
    assert item_first.job_record.get(RefineRecordKey.NEXT_STEP) == "blocked"
    assert item_second.job_record.get(OwnerQuestionRecordKey.HASH) is None
    assert item_second.job_record.get(RefineRecordKey.BLOCKED_BY) == str(unlive_closed)
    assert item_second.job_record.get(RefineRecordKey.NEXT_STEP) == "blocked"

    before_calls = len(model_fake.calls)
    again = plan_refine(store, repo=REPO, source=git_repo)
    assert sorted(w.item.number for w in again.waiting_items) == [first, second]
    assert again.refined_items == []
    assert len(model_fake.calls) == before_calls


def test_later_live_comment_ends_release_wait_and_passes_fact_to_model(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    """After a waited #N receives a `Live since` comment, the next round refines the item, passes
    #N's release tag and live time to the model, posts no owner question, and records the tag
    (#8454)."""
    store.seed_visibility(is_private=True)
    with time_machine.travel(datetime(2026, 12, 1, 10, 0, tzinfo=UTC), tick=False) as clock:
        named = seed_item(store, "In Progress", "P1-High")
        store.as_actor("alice").close_by_hand(named, CloseReason.COMPLETED)
        rel = _release("v0.250.0", datetime(2026, 12, 1, 9, 50, tzinfo=UTC))
        store.comment(named, released_body(rel))

        number = seed_item(store, "New", "P1-High")
        model_fake.answer(
            READY.model_copy(update={"suspected_block": f"Deployment carrying #{named}."})
        )
        refine_round(store, git_repo)
        assert require_item(store, number).job_record.get(RefineRecordKey.NEXT_STEP) == "blocked"

        clock.move_to(datetime(2026, 12, 1, 11, 0, tzinfo=UTC))
        live_at = datetime(2026, 12, 1, 10, 55, tzinfo=UTC)
        store.comment(named, live_body(rel, live_at))

        model_fake.answer(READY)
        refine_round(store, git_repo)

    updated = require_item(store, number)
    assert updated.job_record.get(OwnerQuestionRecordKey.HASH) is None
    assert updated.job_record.get(RefineRecordKey.RELEASE_TAG) == "v0.250.0"
    assert updated.job_record.get(RefineRecordKey.NEXT_STEP) == "ready"
    request_payload = json.loads(proposal_calls(model_fake)[-1].user)
    assert request_payload["release_states"] == [
        {"issue": named, "tag": "v0.250.0", "live_since": "2026-12-01 10:55 UTC"}
    ]


def test_suspected_block_without_own_repo_issue_keeps_person_wait(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    """A suspected block naming no issue of this repository keeps `NextStep.PERSON` (#8454)."""
    store.seed_visibility(is_private=True)
    number = seed_item(store, "New", "P1-High")
    model_fake.answer(
        READY.model_copy(
            update={
                "suspected_block": (
                    "Waiting for upstream ansible-lint release (ansible/ansible-lint#5240)."
                )
            }
        )
    )
    refine_round(store, git_repo)

    updated = require_item(store, number)
    assert updated.job_record.get(RefineRecordKey.NEXT_STEP) == "person"
    assert updated.job_record.get(OwnerQuestionRecordKey.HASH) is not None


def test_release_wait_reads_closed_named_issue_comments_once_and_never_open(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake, monkeypatch: Any
) -> None:
    """A refine round reads comments of closed named issues at most once per round and never reads
    comments of an open named issue (#8454)."""
    store.seed_visibility(is_private=True)
    t0 = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
    closed_live = _seed_live_closed_issue(store, "v0.251.0", t0)
    closed_second = _seed_live_closed_issue(store, "v0.252.0", t0)
    open_named = seed_item(store, "In Progress", "P1-High")

    number = seed_item(store, "New", "P1-High")
    # Seed Suspected block with matching hashes so both request building and reply handling check it.
    from devops_cli.roadmap.body_hash import body_hashes

    outside = "Item"
    section_body = (
        "<!-- devops-roadmap-refine:start -->\n"
        "<!-- checked-at: sha=0123456789abcdef0123456789abcdef01234567 -->\n"
        "## Proposed design\n\n"
        f"### Suspected block\nWait for #{closed_live}, #{closed_second}, and #{open_named}.\n"
        "<!-- devops-roadmap-refine:end -->"
    )
    full_body = f"{outside}\n\n{section_body}"
    store.write_issue_body(number, full_body)
    b_hash, s_hash = body_hashes(full_body)
    store.set_marks(
        require_item(store, number),
        {RefineRecordKey.BODY_HASH: b_hash, RefineRecordKey.SECTION_HASH: s_hash},
    )
    model_fake.answer(
        READY.model_copy(
            update={
                "suspected_block": f"Wait for #{closed_live}, #{closed_second}, and #{open_named}."
            }
        )
    )

    counts: Counter[int] = Counter()
    real_comments_on = store.comments_on

    def _counting_comments(issue_number: int) -> Any:
        counts[issue_number] += 1
        return real_comments_on(issue_number)

    monkeypatch.setattr(store, "comments_on", _counting_comments)
    plan_refine(store, repo=REPO, source=git_repo)

    assert counts[closed_live] == 1
    assert counts[closed_second] == 1
    assert counts[open_named] == 0
