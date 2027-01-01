"""Tests for the `missing_type` title rule of the `retitle` sweep step and the due-job rule for an
untyped title (#12357)."""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

import pytest

from devops_cli.roadmap.due import DueSubject, Job, due_jobs
from devops_cli.roadmap.retitle import skip_hash
from devops_cli.roadmap.steps.retitle import (
    RULE_MISSING_TYPE,
    RULE_UNLISTED_TYPE,
    run_retitle_step,
)
from devops_cli.roadmap.stores.store import ItemField, RetitleRecordKey
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.roadmap_job_result import result_lines

REPO = "example/roadmap"
UNTYPED_TITLE = "The effects table shows an issue number as 7,001"
JOB_COMMENT = "<!-- devops roadmap intake: reason -->\nPlaced."


def _fault(store: InMemoryRoadmapStore, number: int) -> str:
    item = store.item(number)
    assert item is not None
    return str(item.job_record.get(RetitleRecordKey.FAULT) or "")


def test_retitle_step_records_missing_type_and_not_for_an_unlisted_type_word() -> None:
    """An untyped title gets `missing_type`; a title with an unlisted type word gets
    `unlisted_type` and no `missing_type` (#12357)."""
    store = InMemoryRoadmapStore(repo=REPO)
    untyped = store.seed_issue(UNTYPED_TITLE, fields={ItemField.PRIORITY: "P2-Medium"})
    unlisted = store.seed_issue(
        "security(ssh): rotate the host key", fields={ItemField.PRIORITY: "P2-Medium"}
    )

    run_retitle_step(store, repo=REPO)

    assert _fault(store, untyped) == RULE_MISSING_TYPE
    assert _fault(store, unlisted) == RULE_UNLISTED_TYPE
    assert RULE_MISSING_TYPE not in _fault(store, unlisted)


def test_retitle_step_keeps_a_person_edit_of_an_untyped_title(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """An untyped title whose last rename was by a person gets `retitle.skipped`, no
    `missing_type` fault, and a `skipped` result line (#12357)."""
    now = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
    clock_time = [now - timedelta(hours=3)]
    store = InMemoryRoadmapStore(repo=REPO, clock=lambda: clock_time[0])
    number = store.seed_issue("The board is slow", fields={ItemField.PRIORITY: "P2-Medium"})
    clock_time[0] = now - timedelta(hours=2)
    store.comment(number, JOB_COMMENT)
    clock_time[0] = now - timedelta(minutes=30)
    store.rename_by_hand(number, UNTYPED_TITLE)

    with caplog.at_level(logging.INFO):
        run_retitle_step(store, repo=REPO)

    item = store.item(number)
    assert item is not None
    assert item.title == UNTYPED_TITLE
    assert item.job_record.get(RetitleRecordKey.SKIPPED)
    assert RULE_MISSING_TYPE not in _fault(store, number)
    lines = [
        line for line in result_lines(caplog) if line.startswith("roadmap job result: job=retitle")
    ]
    assert any(f"item=#{number}" in line and "result=skipped" in line for line in lines)


def test_retitle_step_keeps_the_title_of_a_parent_tracker() -> None:
    """A parent tracker with an untyped title gets no `missing_type` fault, and another untyped
    item gets it (#12357)."""
    store = InMemoryRoadmapStore(repo=REPO)
    tracker = store.seed_issue(
        UNTYPED_TITLE, fields={ItemField.PRIORITY: "P2-Medium"}, sub_issues=2
    )
    child = store.seed_issue(
        "The effects table is slow", fields={ItemField.PRIORITY: "P2-Medium"}, parent=tracker
    )

    run_retitle_step(store, repo=REPO)

    tracker_item = store.item(tracker)
    assert tracker_item is not None
    assert tracker_item.title == UNTYPED_TITLE
    assert RULE_MISSING_TYPE not in _fault(store, tracker)
    assert _fault(store, child) == RULE_MISSING_TYPE


def test_due_jobs_name_retitle_for_an_untyped_title() -> None:
    """`retitle` is due for an open item with an untyped title and no skip mark (#12357)."""
    store = InMemoryRoadmapStore(repo=REPO)
    number = store.seed_issue(
        UNTYPED_TITLE,
        labels=("type/bug",),
        fields={ItemField.STATUS: "Ready", ItemField.PRIORITY: "P2-Medium"},
    )
    item = store.item(number)
    assert item is not None

    assert Job.RETITLE in due_jobs(DueSubject(item=item))


def test_retitle_step_rechecks_an_item_with_a_checked_mark_and_no_missing_type_fault() -> None:
    """An item that an earlier check left clear gets `missing_type` in one run, even when it
    holds a `retitle.checked` mark and another recorded fault (#12357)."""
    store = InMemoryRoadmapStore(repo=REPO)
    clear = store.seed_issue(UNTYPED_TITLE, fields={ItemField.PRIORITY: "P2-Medium"})
    other = store.seed_issue(UNTYPED_TITLE, fields={ItemField.PRIORITY: "P2-Medium"})
    for number, fault in ((clear, None), (other, "missing_section:Problem description")):
        item = store.item(number)
        assert item is not None
        marks = {RetitleRecordKey.CHECKED: skip_hash(item)}
        if fault is not None:
            marks[RetitleRecordKey.FAULT] = fault
        store.set_marks(item, marks)

    run_retitle_step(store, repo=REPO)

    assert _fault(store, clear) == RULE_MISSING_TYPE
    assert _fault(store, other) == RULE_MISSING_TYPE


def test_retitle_step_leaves_a_rechecked_item_out_of_the_next_run() -> None:
    """After a recheck records `missing_type`, the next run evaluates no item (#12357)."""
    store = InMemoryRoadmapStore(repo=REPO)
    number = store.seed_issue(UNTYPED_TITLE, fields={ItemField.PRIORITY: "P2-Medium"})
    item = store.item(number)
    assert item is not None
    store.set_marks(item, {RetitleRecordKey.CHECKED: skip_hash(item)})

    run_retitle_step(store, repo=REPO)
    second = run_retitle_step(store, repo=REPO)

    assert _fault(store, number) == RULE_MISSING_TYPE
    assert second.lines == ()
