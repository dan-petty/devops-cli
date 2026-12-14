"""Tests that `RefinePlan.queue` excludes waiting items while keeping items after the limit (#9204)."""

from __future__ import annotations

from devops_cli.config.constants import (
    CONST_ROADMAP_REFINE_COMMENT_MARKER,
    CONST_ROADMAP_REFINE_RULES_SINCE,
)
from devops_cli.roadmap.body_hash import body_hashes
from devops_cli.roadmap.refine.refine import NextStep, _select_round
from devops_cli.roadmap.stores.store import ItemField, RefineRecordKey
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore, encode_job_record, with_record


def test_refine_queue_excludes_waiting_items_from_ordered_count() -> None:
    """With 3 ordered items where 1 waits for a person, `RefinePlan.queue` is 2."""
    store = InMemoryRoadmapStore()
    store.seed_issue(
        "feat(cli): first item",
        fields={ItemField.STATUS: "New", ItemField.PRIORITY: "P1-High"},
    )
    raw = "Needs answer from a person."
    raw_hash, section_hash = body_hashes(raw)
    waiting_body = with_record(
        raw,
        encode_job_record(
            {},
            {
                RefineRecordKey.NEXT_STEP: NextStep.PERSON.value,
                RefineRecordKey.BODY_HASH: raw_hash,
                RefineRecordKey.SECTION_HASH: section_hash,
                RefineRecordKey.RULES: CONST_ROADMAP_REFINE_RULES_SINCE.isoformat(),
            },
        ),
    )
    waiting_number = store.seed_issue(
        "feat(cli): waiting item",
        body=waiting_body,
        fields={ItemField.STATUS: "New", ItemField.PRIORITY: "P1-High"},
    )
    store.comment(
        waiting_number,
        f"{CONST_ROADMAP_REFINE_COMMENT_MARKER}\nNext step: a person answers the question.",
    )
    store.seed_issue(
        "feat(cli): third item",
        fields={ItemField.STATUS: "New", ItemField.PRIORITY: "P1-High"},
    )

    selected, waiting, queue = _select_round(store, item_number=None, limit=5)

    assert len(selected) == 2
    assert len(waiting) == 1
    assert waiting[0].step is NextStep.PERSON
    assert queue == 2


def test_refine_queue_keeps_items_after_the_round_limit() -> None:
    """With 5 ordered items, limit 2, and 0 waiting items, `RefinePlan.queue` is 5."""
    store = InMemoryRoadmapStore()
    for idx in range(1, 6):
        store.seed_issue(
            f"feat(cli): backlog item {idx}",
            fields={ItemField.STATUS: "New", ItemField.PRIORITY: "P1-High"},
        )

    selected, waiting, queue = _select_round(store, item_number=None, limit=2)

    assert len(selected) == 2
    assert len(waiting) == 0
    assert queue == 5
