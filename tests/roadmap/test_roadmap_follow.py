"""The console of a run (#3076): the runner Job of the last implement run, from one read of the
item."""

from __future__ import annotations

from devops_cli.lang import MESSAGES
from devops_cli.roadmap.follow import follow_command, follow_state, render_state
from devops_cli.roadmap.stores.store import ImplementRecordKey, Item

TEXTS = MESSAGES.roadmap


def _item(job: str | None = None, state: str | None = None) -> Item:
    """An item whose job record holds the runner Job `job` and its state."""
    record = {}
    if job is not None:
        record[ImplementRecordKey.JOB] = job
    if state is not None:
        record[ImplementRecordKey.JOB_STATE] = state
    return Item(number=7, title="work", url="https://example.com/7", job_record=record)


def test_an_item_with_no_job_is_named_as_never_run() -> None:
    assert render_state(follow_state(_item(), 7)) == TEXTS.follow_never_run.format(number=7)


def test_a_running_job_has_no_line_before_its_live_log() -> None:
    assert render_state(follow_state(_item("runner-7"), 7)) == ""


def test_an_ended_job_is_named_with_its_state() -> None:
    assert render_state(follow_state(_item("runner-7", "succeeded"), 7)) == (
        TEXTS.follow_ended.format(job="runner-7", state="succeeded")
    )


def test_the_follow_command_names_the_item() -> None:
    assert follow_command(7) == "devops roadmap follow 7"
