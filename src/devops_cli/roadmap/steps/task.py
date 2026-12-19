"""The step `task`: the task job (#10748, #10746, #10747). It picks the item. In the mode `on` it
then runs the agent once, with read tools only, and ends with the verdict of its reply or `stopped`;
a reply goes to the publish step, which makes every write. In any other mode it makes no model call
and no write, and ends `planned`."""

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

    from devops_cli.roadmap.task_agent import TaskReply
    from devops_cli.roadmap.task_publish import TaskPublish

RESULT_PLANNED = "planned"


@dataclass(frozen=True)
class TaskResult:
    """The result line of one run of the step `task`."""

    repo: str
    mode: RowMode
    item: int | None
    result: str = RESULT_PLANNED
    reply: dict[str, object] | None = None
    published: dict[str, object] | None = None

    def to_json(self) -> str:
        """One JSON line: the repository, the mode, the item and the result. After an agent run
        that gave a reply, the line holds the reply under `reply` and, after the publish step, what it
        wrote under `published`."""
        line: dict[str, object] = {
            "repo": self.repo,
            "mode": self.mode,
            "item": self.item,
            "result": self.result,
        }
        if self.reply is not None:
            line["reply"] = self.reply
        if self.published is not None:
            line["published"] = self.published
        return json.dumps(line)


def run_task(
    store: RoadmapStore,
    repo: str,
    *,
    mode: RowMode,
    item: int | None,
    agent: Callable[[Item], TaskRun] | None = None,
    publish: Callable[[Item, TaskReply], TaskPublish] | None = None,
) -> TaskResult:
    """Pick the item (`item`, else the due one). In the mode `on`, run `agent` on it and end with
    its result, then give a reply to `publish`, which writes it. Else end `planned` and write
    nothing. A stop gives no reply, so nothing is written."""
    items = store.open_items()
    if item is None:
        picked = task_candidate(items)
        item = picked.number if picked is not None else None
    chosen = next((candidate for candidate in items if candidate.number == item), None)
    if mode != "on" or agent is None or chosen is None:
        return TaskResult(repo=repo, mode=mode, item=item)
    outcome = agent(chosen)
    reply = outcome.reply.model_dump(mode="json") if outcome.reply is not None else None
    published: dict[str, object] | None = None
    if outcome.reply is not None and publish is not None:
        made = publish(chosen, outcome.reply)
        published = {
            "made": made.made,
            "skipped": made.skipped,
            "closed": made.closed,
            "returned": made.returned,
        }
    return TaskResult(
        repo=repo, mode=mode, item=item, result=outcome.result, reply=reply, published=published
    )


__all__ = ["RESULT_PLANNED", "TaskResult", "run_task"]
