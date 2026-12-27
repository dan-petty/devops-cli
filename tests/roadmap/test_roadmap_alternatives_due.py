"""One rule says that the alternatives check of an item is due: the round and `due_jobs`, which
`devops roadmap explain` prints, give the same answer (#11798)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from devops_cli.roadmap.alternatives import body_hash_of, select_items
from devops_cli.roadmap.due import DueSubject, Job, due_jobs
from devops_cli.roadmap.stores.store import AlternativesRecordKey, ItemField
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore

pytestmark = pytest.mark.usefixtures("keyring_store")

NOW = datetime(2026, 12, 26, 12, 0, tzinfo=UTC)
RECHECK_DAYS = 12  # Not the default, so a reader of the default fails.
LIMIT = NOW - timedelta(days=RECHECK_DAYS)
SECOND = timedelta(seconds=1)
BODY = "The job needs to read every file of a directory."
CHECKED, BODY_HASH, ADR_HASH = (
    AlternativesRecordKey.CHECKED_AT,
    AlternativesRecordKey.BODY_HASH,
    AlternativesRecordKey.ADR_HASH,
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
