"""The step `task`: step 1 of 3 of the task job (#10748). It picks the item, makes no model call
and no write, and ends with the result `planned`. The agent step and the publish step follow."""

from __future__ import annotations

import json
from dataclasses import dataclass

from devops_cli.config.defaults import RowMode
from devops_cli.roadmap.stores.store import RoadmapStore
from devops_cli.roadmap.task_due import task_candidate

RESULT_PLANNED = "planned"


@dataclass(frozen=True)
class TaskResult:
    """The result line of one run of the step `task`."""

    repo: str
    mode: RowMode
    item: int | None
    result: str = RESULT_PLANNED

    def to_json(self) -> str:
        """One JSON line: the repository, the mode, the item and the result."""
        return json.dumps(
            {"repo": self.repo, "mode": self.mode, "item": self.item, "result": self.result}
        )


def run_task(store: RoadmapStore, repo: str, *, mode: RowMode, item: int | None) -> TaskResult:
    """Pick the item (`item`, else the due one) and end `planned`. Nothing is written."""
    if item is None:
        picked = task_candidate(store.open_items())
        item = picked.number if picked is not None else None
    return TaskResult(repo=repo, mode=mode, item=item)


__all__ = ["RESULT_PLANNED", "TaskResult", "run_task"]
