"""The `retitle` sweep step records `retitle.skipped` on person edits (#4620) and `retitle.checked`
on checked items (#4038, #5507), re-checking when title, body, or `stage.pr` changes."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from devops_cli.roadmap.retitle import RetitleResult, retitle_items
from devops_cli.roadmap.steps.retitle import run_retitle_step
from devops_cli.roadmap.stores.store import ItemField, RetitleRecordKey, StageRecordKey
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore, JobWrite

REPO = "example/roadmap"
LONG = "Shorten the title of an item that a job leaves out because it is too long"
OLD = f"fix(roadmap): {LONG}"
OTHER_LONG = "Shorten the title of an item that a person edited after the job left it"
JOB_COMMENT = "<!-- devops roadmap intake: reason -->\nPlaced."


class Clock:
    """A clock that a test moves, so that the order of events is exact."""

    def __init__(self) -> None:
        self.now = datetime(2026, 11, 4, 12, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        self.now += timedelta(minutes=1)
        return self.now


class CountingStore(InMemoryRoadmapStore):
    """Tracks comment and rename reads across sweep rounds."""

    def __init__(self) -> None:
        super().__init__(repo=REPO, clock=Clock())
        self.decision_reads: list[str] = []

    def comments_on(self, number: int) -> Any:
        self.decision_reads.append("comments_on")
        return super().comments_on(number)

    def last_renamed_at(self, number: int) -> Any:
        self.decision_reads.append("last_renamed_at")
        return super().last_renamed_at(number)


@pytest.fixture
def store() -> CountingStore:
    return CountingStore()


def _item(store: InMemoryRoadmapStore, title: str = OLD, status: str = "Ready") -> int:
    return store.seed_issue(
        title,
        body="It asks for one change.",
        fields={ItemField.PRIORITY: "P2-Medium", ItemField.STATUS: status},
    )


def _person_edited(store: InMemoryRoadmapStore) -> int:
    number = _item(store)
    store.comment(number, JOB_COMMENT)
    store.rename_by_hand(number, f"fix(roadmap): {OTHER_LONG}")
    return number


def _skip_marks(store: InMemoryRoadmapStore) -> list[JobWrite]:
    return [w for w in store.job_writes() if w.key == RetitleRecordKey.SKIPPED.value]


def _numbers(store: InMemoryRoadmapStore) -> list[int]:
    return [item.number for item in retitle_items(store)]


def test_person_edit_writes_skip_mark_and_leaves_item_out_of_next_round(
    store: CountingStore,
) -> None:
    number = _person_edited(store)

    first = run_retitle_step(store, repo=REPO)
    second = run_retitle_step(store, repo=REPO)

    assert [(line.item, line.result) for line in first.lines] == [(number, RetitleResult.SKIPPED)]
    assert [w.number for w in _skip_marks(store)] == [number]
    assert _numbers(store) == []
    assert second.lines == ()


def test_skip_mark_holds_sha256_and_never_changes_hash(store: CountingStore) -> None:
    number = _person_edited(store)
    run_retitle_step(store, repo=REPO)

    (mark,) = _skip_marks(store)
    assert mark.value is not None
    assert len(mark.value) == 64
    assert int(mark.value, 16) >= 0

    item = store.item(number)
    assert item is not None
    assert item.job_record.get(RetitleRecordKey.SKIPPED) == mark.value
    assert "retitle.skipped" not in item.body


def test_checked_mark_frees_limit_and_returns_on_title_body_or_stage_pr_change(
    store: CountingStore,
) -> None:
    first = _item(store)
    second = _item(store, f"fix(roadmap): {OTHER_LONG}")

    r1 = run_retitle_step(store, repo=REPO, limit=1)
    r2 = run_retitle_step(store, repo=REPO, limit=1)
    assert [line.item for line in r1.lines] == [first]
    assert [line.item for line in r2.lines] == [second]
    assert run_retitle_step(store, repo=REPO, limit=1).lines == ()

    # Comment alone does not re-select the item.
    store.comment(first, "A person asks about the title.")
    assert run_retitle_step(store, repo=REPO).lines == ()

    # Title, body, or stage.pr change re-selects the item.
    store.rename_by_hand(first, f"fix(roadmap): {OTHER_LONG}")
    assert [line.item for line in run_retitle_step(store, repo=REPO).lines] == [first]

    store.write_issue_body(first, "Updated body.")
    assert [line.item for line in run_retitle_step(store, repo=REPO).lines] == [first]

    pull = store.seed_pull("docs(spec): plan #1 repair", head_ref="docs/plan")
    item = store.item(first)
    assert item is not None
    store.set_marks(item, {StageRecordKey.PR: str(pull)})
    assert [line.item for line in run_retitle_step(store, repo=REPO).lines] == [first]


def test_repeat_round_costs_no_comment_or_rename_reads(store: CountingStore) -> None:
    _person_edited(store)
    store.decision_reads.clear()
    run_retitle_step(store, repo=REPO)
    reads = list(store.decision_reads)
    assert reads == ["comments_on", "last_renamed_at"]

    run_retitle_step(store, repo=REPO)
    assert store.decision_reads == reads
