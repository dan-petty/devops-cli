"""One rule says that the alternatives check of an item is due: the round and `due_jobs`, which
`devops roadmap explain` prints, give the same answer (#11798)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from devops_cli.roadmap.alternatives import (
    AlternativesWriter,
    _skip_check,
    body_hash_of,
    select_items,
)
from devops_cli.roadmap.alternatives_due import check_is_due
from devops_cli.roadmap.due import DueSubject, Job, due_jobs
from devops_cli.roadmap.refine.refine import recorded_check
from devops_cli.roadmap.stores.store import AlternativesRecordKey, CloseReason, Item, ItemField
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore

pytestmark = pytest.mark.usefixtures("keyring_store")

NOW = datetime(2026, 12, 26, 12, 0, tzinfo=UTC)
RECHECK_DAYS = 12  # Not the default, so a reader of the default fails.
LIMIT = NOW - timedelta(days=RECHECK_DAYS)
SECOND = timedelta(seconds=1)
BODY = "The job needs to read every file of a directory."
CHECKED, BODY_HASH, ADR_HASH, VERDICT = (
    AlternativesRecordKey.CHECKED_AT,
    AlternativesRecordKey.BODY_HASH,
    AlternativesRecordKey.ADR_HASH,
    AlternativesRecordKey.VERDICT,
)


@pytest.mark.parametrize("status", ["New", "Ready"])
@pytest.mark.parametrize(
    ("title", "marks", "is_due"),
    [
        pytest.param("feat(app): scan", {}, False, id="current"),
        pytest.param("feat(app): scan", {CHECKED: LIMIT.isoformat()}, False, id="at-the-limit"),
        pytest.param("feat(app): scan", {CHECKED: (LIMIT - SECOND).isoformat()}, True, id="old"),
        pytest.param("feat(app): scan", {CHECKED: "yesterday"}, True, id="no-time"),
        pytest.param("feat(app): scan", {CHECKED: None}, True, id="no-check"),
        pytest.param("feat(app): scan", {BODY_HASH: "other"}, True, id="other-text"),
        pytest.param("feat(app): scan", {ADR_HASH: "other"}, True, id="other-adrs"),
        pytest.param("feat(app): scan", {VERDICT: "none"}, True, id="no-block"),
        pytest.param("docs(app): scan", {ADR_HASH: None}, False, id="skip-class"),
        pytest.param(
            "docs(app): scan", {CHECKED: (LIMIT - SECOND).isoformat()}, True, id="old-skip-class"
        ),
    ],
)
def test_the_round_and_the_due_jobs_give_one_answer(
    title: str, marks: dict[AlternativesRecordKey, str | None], is_due: bool, status: str
) -> None:
    store = InMemoryRoadmapStore(repo="example/app")
    number = store.seed_issue(
        title,
        body=BODY,
        fields={ItemField.PRIORITY: "P2-Medium", ItemField.STATUS: status},
        author_association="COLLABORATOR",
    )
    seeded = store.item(number)
    assert seeded is not None
    recorded = {CHECKED: NOW.isoformat(), BODY_HASH: body_hash_of(BODY), ADR_HASH: "now"}
    store.set_marks(seeded, {**recorded, **marks})
    item = store.item(number)
    assert item is not None

    selection = select_items(
        store,
        item_number=None,
        limit=5,
        recheck_days=RECHECK_DAYS,
        retry_days=3,
        now=NOW,
        adr_hash="now",
    )
    subject = DueSubject(
        item, now=NOW, alternatives_recheck_days=RECHECK_DAYS, alternatives_adr_hash="now"
    )

    taken = [found.number for found in selection.selected] == [number]
    assert (taken, Job.ALTERNATIVES in due_jobs(subject)) == (is_due, is_due)


@pytest.mark.parametrize("title", ["feat(app): scan", "docs(app): scan"])
def test_a_verdict_with_no_block_is_due_until_a_check_puts_the_block_back(title: str) -> None:
    """Refine reads a verdict with no block as no check and waits (`recorded_check`), so the check
    is due, also for a skip class. The written check has a block, so no later round takes the
    item (#11968)."""
    store = InMemoryRoadmapStore(repo="example/app")
    number = store.seed_issue(
        title,
        body=BODY,
        fields={ItemField.PRIORITY: "P2-Medium", ItemField.STATUS: "New"},
        author_association="COLLABORATOR",
    )

    def item() -> Item:
        found = store.item(number)
        assert found is not None
        return found

    def is_due() -> bool:
        return check_is_due(item(), recheck_days=RECHECK_DAYS, now=NOW, adr_hash=None)

    AlternativesWriter(store, "example/app").settle(_skip_check(item(), "docs", NOW))
    with_block = is_due()
    store.write_issue_body(number, BODY)
    without_block = is_due(), recorded_check(item(), item().body)
    AlternativesWriter(store, "example/app").settle(_skip_check(item(), "docs", NOW))

    assert (with_block, without_block, is_due()) == (False, (True, None), False)


@pytest.mark.parametrize("held", ["closed", "claimed", "Blocked", "Planned"])
def test_an_item_that_no_round_takes_is_not_checked_for_a_block_that_is_gone(held: str) -> None:
    """A closed item, an item with an owner and an item past Ready can hold a verdict with no
    block. No round takes them, so the rule of the block starts no check there (#11968)."""
    store = InMemoryRoadmapStore(repo="example/app")
    status = held if held in {"Blocked", "Planned"} else "New"
    number = store.seed_issue(
        "feat(app): scan",
        body=BODY,
        fields={ItemField.PRIORITY: "P2-Medium", ItemField.STATUS: status},
        labels=("owner/human",) if held == "claimed" else (),
        author_association="COLLABORATOR",
    )
    seeded = store.item(number)
    assert seeded is not None
    store.set_marks(
        seeded,
        {
            CHECKED: NOW.isoformat(),
            BODY_HASH: body_hash_of(BODY),
            VERDICT: "none",
        },
    )
    if held == "closed":
        store.close(number, CloseReason.COMPLETED)

    selection = select_items(
        store, item_number=None, limit=5, recheck_days=RECHECK_DAYS, retry_days=3, now=NOW
    )

    assert selection.selected == []
