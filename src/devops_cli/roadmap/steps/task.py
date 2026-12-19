"""The step `task`: steps 1 and 2 of 3 of the task job (#10748, #10746). It picks the item. In the
mode `on` it then runs the agent once, with read tools only, and ends with the verdict of its reply
or `stopped`; in any other mode it makes no model call and ends `planned`. It makes no write: the
publish step makes each write that the reply proposes."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import TYPE_CHECKING

from devops_cli.config.defaults import RowMode
from devops_cli.roadmap.stores.store import Item, RoadmapStore
from devops_cli.roadmap.task_agent import TaskRun
from devops_cli.roadmap.task_due import task_candidate

if TYPE_CHECKING:
    from collections.abc import Callable

RESULT_PLANNED = "planned"


@dataclass(frozen=True)
class TaskResult:
    """The result line of one run of the step `task`."""

    repo: str
    mode: RowMode
    item: int | None
    result: str = RESULT_PLANNED
    reply: dict[str, object] | None = None

    def to_json(self) -> str:
        """One JSON line: the repository, the mode, the item and the result. After an agent run
        that gave a reply, the line holds the reply under `reply` for the publish step."""
        line: dict[str, object] = {
            "repo": self.repo,
            "mode": self.mode,
            "item": self.item,
            "result": self.result,
        }
        if self.reply is not None:
            line["reply"] = self.reply
        return json.dumps(line)


def run_task(
    store: RoadmapStore,
    repo: str,
    *,
    mode: RowMode,
    item: int | None,
    agent: Callable[[Item], TaskRun] | None = None,
) -> TaskResult:
    """Pick the item (`item`, else the due one). In the mode `on`, run `agent` on it and end with
    its result. Else end `planned`. Nothing is written."""
    items = store.open_items()
    if item is None:
        picked = task_candidate(items)
        item = picked.number if picked is not None else None
    chosen = next((candidate for candidate in items if candidate.number == item), None)
    if mode != "on" or agent is None or chosen is None:
        return TaskResult(repo=repo, mode=mode, item=item)
    outcome = agent(chosen)
    reply = outcome.reply.model_dump(mode="json") if outcome.reply is not None else None
    return TaskResult(repo=repo, mode=mode, item=item, result=outcome.result, reply=reply)


__all__ = ["RESULT_PLANNED", "TaskResult", "run_task"]
