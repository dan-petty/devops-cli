"""The state of a stop of an item (#3648): its step, the class of its failure and the action that
is left.

`devops roadmap explain` and `devops roadmap inbox` read the state from the job record of the item
that they read already, so the state costs no GitHub request. `stop_state_of` takes an `Item` and
reads no client and no network. The class and the action left print as the record holds them, with
no lookup of a table, so a value that a hand edit or an earlier runner image wrote still prints.
"""

from __future__ import annotations

from dataclasses import dataclass

from devops_cli.roadmap.stores.store import ImplementRecordKey, Item

__all__ = ["StopState", "stop_state_of"]


@dataclass(frozen=True)
class StopState:
    """The state of a stop of an item: the step that stopped it, the class of its failure and the
    action that is left. A class and an action that the record does not hold are empty."""

    step: str
    failure_class: str = ""
    action_left: str = ""


def stop_state_of(item: Item) -> StopState | None:
    """The state of the stop in the job record of `item`, or None when the record holds no
    `implement.stopped`."""
    record = item.job_record
    step = record.get(ImplementRecordKey.STOPPED)
    if not step:
        return None
    return StopState(
        step=step,
        failure_class=record.get(ImplementRecordKey.FAILURE) or "",
        action_left=record.get(ImplementRecordKey.LEFT_ACTION) or "",
    )
