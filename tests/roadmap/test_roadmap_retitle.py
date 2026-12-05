"""Intake refuses a new candidate with a long summary, inbox lists blocked long-titled items,
and the `retitle` status-lane sweep step records faults for long summaries (#3486, #5507)."""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from devops_cli.config.constants import CONST_ROADMAP_LABELS_PATH
from devops_cli.config.defaults import DEFAULT_ROADMAP_RETITLE_LIMIT
from devops_cli.exceptions.validation import ValidationError
from devops_cli.roadmap.inbox import InboxKind, read_inbox
from devops_cli.roadmap.intake.intake import NewCandidate
from devops_cli.roadmap.run import DEFAULT_DUE_TABLE, MODEL_ROWS, NO_MODEL_ROWS
from devops_cli.roadmap.steps.retitle import RULE_TITLE_LENGTH, run_retitle_step
from devops_cli.roadmap.stores.store import ItemField, RetitleRecordKey
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.roadmap_job_result import result_lines

REPO = "example/roadmap"
LONG = "Shorten the title of an item that a job leaves out because it is too long"
OLD = f"fix(roadmap): {LONG}"


class Clock:
    """A clock that a test moves, so that the order of events is exact."""

    def __init__(self) -> None:
        self.now = datetime(2026, 11, 4, 12, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        self.now += timedelta(minutes=1)
        return self.now


@pytest.fixture
def store() -> InMemoryRoadmapStore:
    return InMemoryRoadmapStore(repo=REPO, clock=Clock())


def _item(store: InMemoryRoadmapStore, title: str = OLD, status: str = "Ready") -> int:
    return store.seed_issue(
        title,
        body="It asks for one change.",
        fields={ItemField.PRIORITY: "P2-Medium", ItemField.STATUS: status},
    )


def test_the_inbox_lists_a_blocked_item_whose_title_summary_is_over_the_limit(
    store: InMemoryRoadmapStore,
) -> None:
    store.seed_file(CONST_ROADMAP_LABELS_PATH, "- name: type/bug\n  color: D73A4A\n")
    store.seed_label("type/bug", "D73A4A")
    number = _item(store, status="Blocked")

    inbox = read_inbox(
        store,
        repo=REPO,
        now=datetime(2026, 11, 5, tzinfo=UTC),
        planned_limit=20,
        draft_days=7,
        wait_days=7,
    )

    assert [line.number for line in inbox.jobs if line.kind is InboxKind.BLOCKED] == [number]


def test_a_new_candidate_with_a_summary_over_the_limit_is_refused() -> None:
    candidate = NewCandidate(title="fix(roadmap): " + "x" * 61, body="Body.")

    with pytest.raises(ValidationError, match=r"61 characters.*limit is 60"):
        candidate.refuse_long_summary()


def test_a_new_candidate_with_a_summary_at_the_limit_is_kept() -> None:
    candidate = NewCandidate(title="fix(roadmap): " + "x" * 60, body="Body.")

    assert candidate.refuse_long_summary() is None


def test_the_intake_command_refuses_a_long_summary_and_writes_no_issue(
    cli: Callable[..., Any], roadmap_store: InMemoryRoadmapStore, tmp_path: Path
) -> None:
    body = tmp_path / "body.md"
    body.write_text("A body that is long enough.", encoding="utf-8")

    result = cli(
        "roadmap",
        "intake",
        "--repo",
        REPO,
        "--title",
        "fix(roadmap): " + "x" * 61,
        "--body-file",
        str(body),
        "--confirm",
    )

    assert result.exit_code == 1
    assert "61" in result.output
    assert "60" in result.output
    assert roadmap_store.issues() == []
    assert roadmap_store.job_writes() == []


def test_retitle_status_row_marks_up_to_limit_with_fault_and_logs_result_line(
    store: InMemoryRoadmapStore, caplog: pytest.LogCaptureFixture
) -> None:
    numbers = [_item(store) for _ in range(DEFAULT_ROADMAP_RETITLE_LIMIT + 1)]
    retitle_row = next(row for row in NO_MODEL_ROWS if row.name == "retitle")
    assert all(row.name != "retitle" for row in MODEL_ROWS)
    assert any(row.name == "retitle" for row in DEFAULT_DUE_TABLE)

    with caplog.at_level(logging.INFO):
        retitle_row.runner(store=store, repo=REPO)

    faulted = [
        n
        for n in numbers
        if (item := store.item(n)) is not None
        and RULE_TITLE_LENGTH in (item.job_record.get(RetitleRecordKey.FAULT) or "")
    ]
    assert len(faulted) == DEFAULT_ROADMAP_RETITLE_LIMIT
    assert any(
        line.startswith("roadmap job result: job=retitle") and "result=fault" in line
        for line in result_lines(caplog)
    )
    assert run_retitle_step(store, repo=REPO).lines[0].item == numbers[-1]
