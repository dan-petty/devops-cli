"""The console of a roadmap run (#3076): the runner Job of the last implement run of an item.

One read of the item gives its runner Job and the state that the Service recorded for it, so the
command sends one GitHub request. While the Job runs, `follow_live` adds the masked tail of the log
of its pod.
"""

from __future__ import annotations

from dataclasses import dataclass

from devops_cli.lang import MESSAGES
from devops_cli.roadmap.stores.store import ImplementRecordKey, Item

__all__ = [
    "FollowState",
    "follow_command",
    "follow_state",
    "render_state",
]


@dataclass(frozen=True)
class FollowState:
    """What one read of an item gives the console: its number, the runner Job that runs or ran it,
    and the state that the Service recorded for the Job, which is None while the Job runs."""

    number: int
    job: str | None = None
    job_state: str | None = None


def follow_state(item: Item, number: int) -> FollowState:
    """The state of the console for `item`, whose number is `number`."""
    record = item.job_record
    return FollowState(
        number=number,
        job=record.get(ImplementRecordKey.JOB),
        job_state=record.get(ImplementRecordKey.JOB_STATE),
    )


def render_state(state: FollowState) -> str:
    """The lines before the live log: that the item never ran, or how its Job ended. Empty while
    the Job runs."""
    if state.job is None:
        return MESSAGES.roadmap.follow_never_run.format(number=state.number)
    if state.job_state is None:
        return ""
    return MESSAGES.roadmap.follow_ended.format(job=state.job, state=state.job_state)


def follow_command(number: int) -> str:
    """The command that follows the run of issue `number`."""
    return MESSAGES.roadmap.follow_command.format(number=number)
