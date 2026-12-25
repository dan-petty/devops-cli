"""The step `task`: the task job (#10748, #10746, #10747). It picks the item. In the mode `on` it
then runs the agent once, with read tools only, and ends with the verdict of its reply or `stopped`;
a reply goes to the publish step, which makes every write, and a stop goes on record with its reason
(#11368). An item that is not due any more ends `not_due`. In any other mode it makes no model call
and no write, and ends `planned`."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import TYPE_CHECKING

from devops_cli.config.defaults import RowMode
from devops_cli.exceptions import DevOpsCLIError
from devops_cli.roadmap.failure import is_refused_request, is_transient_fault
from devops_cli.roadmap.stores.store import Item, RoadmapStore
from devops_cli.roadmap.task_agent import TaskRun
from devops_cli.roadmap.task_due import runnable_tasks

if TYPE_CHECKING:
    from collections.abc import Callable

    from devops_cli.roadmap.task_agent import TaskReply
    from devops_cli.roadmap.task_publish import TaskPublish

RESULT_PLANNED = "planned"
RESULT_NOT_DUE = "not_due"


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
    stop: Callable[[Item, str], None] | None = None,
) -> TaskResult:
    """Pick the item (`item`, else the first due one). In the mode `on`, run `agent` on it and end
    with its result, then give a reply to `publish`, which writes it, or the reason of a stop to
    `stop`, which also gets the reason of a model request that the provider refused and of a publish
    that GitHub refused. Else end `planned` and write
    nothing. A Workflow can wait for its lane while a person takes `item`, so an item that is not
    due any more gets no run and ends `not_due`."""
    due = runnable_tasks(store)
    if item is None and due:
        item = due[0].number
    if mode != "on" or agent is None or item is None:
        return TaskResult(repo=repo, mode=mode, item=item)
    chosen = next((candidate for candidate in due if candidate.number == item), None)
    if chosen is None:
        return TaskResult(repo=repo, mode=mode, item=item, result=RESULT_NOT_DUE)
    try:
        outcome = agent(chosen)
    except DevOpsCLIError as exc:
        if stop is not None and is_refused_request(exc):
            stop(chosen, f"The provider refused the model request: {exc}")
        raise
    if outcome.reply is None and stop is not None:
        stop(chosen, outcome.reason)
    reply = outcome.reply.model_dump(mode="json") if outcome.reply is not None else None
    published: dict[str, object] | None = None
    if outcome.reply is not None and publish is not None:
        try:
            made = publish(chosen, outcome.reply)
        except DevOpsCLIError as exc:
            # A new run meets the same refusal, so the item waits for a person (#11368).
            if stop is not None and not is_transient_fault(exc):
                stop(chosen, f"The publish of the reply failed: {exc}")
            raise
        published = {
            "made": made.made,
            "skipped": made.skipped,
            "closed": made.closed,
            "returned": made.returned,
        }
    return TaskResult(
        repo=repo, mode=mode, item=item, result=outcome.result, reply=reply, published=published
    )


__all__ = ["RESULT_NOT_DUE", "RESULT_PLANNED", "TaskResult", "run_task"]
