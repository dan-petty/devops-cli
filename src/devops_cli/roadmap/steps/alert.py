"""The alert run of the step `task`: investigate one alert issue before refine plans it (#12183).

In the mode `shadow` the run ends with its result line only, and in the mode `on` it writes one
comment. Both record the episode, so one episode gets one run. The step reads the due check again,
because a Workflow can wait for its lane. It reads the visibility of the repository at the start and
again right before the comment: a repository that is not private gets no run and no comment.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING

from devops_cli.config.defaults import AlertRunMode
from devops_cli.exceptions import DevOpsCLIError
from devops_cli.roadmap.alert_agent import AlertRun
from devops_cli.roadmap.alert_due import current_episode, due_alerts, is_private
from devops_cli.roadmap.alert_publish import (
    check_reply,
    publish_alert,
    publish_stop,
    record_run,
    report,
)
from devops_cli.roadmap.failure import is_refused_request
from devops_cli.roadmap.incident import sanitize_public_text

if TYPE_CHECKING:
    from devops_cli.roadmap.alert_tools import AlertEvidence, EvidenceCheck
    from devops_cli.roadmap.stores.store import Item, RoadmapStore

RESULT_NOT_DUE = "not_due"
RESULT_NOT_PRIVATE = "not_private"


@dataclass(frozen=True)
class AlertResult:
    """The result line of one alert run."""

    repo: str
    mode: AlertRunMode
    item: int
    result: str
    report: str | None = None
    comment: str | None = None

    def to_json(self) -> str:
        """One JSON line. `report` holds the masked text that the mode `shadow` does not post, and
        `comment` the URL of the comment."""
        line: dict[str, object] = {
            "repo": self.repo,
            "job": "alert",
            "mode": self.mode,
            "item": self.item,
            "result": self.result,
        }
        if self.report is not None:
            line["report"] = self.report
        if self.comment is not None:
            line["comment"] = self.comment
        return json.dumps(line)


def run_alert(
    store: RoadmapStore,
    repo: str,
    item: Item,
    *,
    mode: AlertRunMode,
    max_runs_per_day: int,
    agent: Callable[[Item, str], AlertRun],
    check: Callable[[AlertEvidence], EvidenceCheck],
    now: datetime,
) -> AlertResult:
    """Run `agent` on `item` once, check its evidence with `check`, and write the result."""

    def ended(result: str, text: str | None = None, comment: str | None = None) -> AlertResult:
        return AlertResult(repo, mode, item.number, result, text, comment)

    if mode == "off":
        return ended(RESULT_NOT_DUE)
    if not is_private(store):
        return ended(RESULT_NOT_PRIVATE)
    if not due_alerts(store, max_runs_per_day=max_runs_per_day, items=[item], now=now):
        return ended(RESULT_NOT_DUE)
    episode = current_episode(store, item)
    try:
        run = agent(item, episode)
    except DevOpsCLIError as exc:
        # A new run meets the same refusal, so the episode counts as done (#11368).
        if is_refused_request(exc) and mode == "on" and is_private(store):
            refused = AlertRun("refused", reason=f"The provider refused the model request: {exc}")
            publish_stop(store, item, refused, episode=episode, now=now)
        raise
    checked = check_reply(run.reply, check) if run.reply is not None else None
    result = checked.step.value if checked is not None else run.result
    if mode == "shadow":
        record_run(store, item, episode, now)
        text = report(checked, run.use) if checked is not None else sanitize_public_text(run.reason)
        return ended(result, text)
    if not is_private(store):
        return ended(RESULT_NOT_PRIVATE)
    if checked is None:
        return ended(result, comment=publish_stop(store, item, run, episode=episode, now=now))
    url = publish_alert(store, item, checked, run.use, episode=episode, now=now)
    return ended(result, comment=url)


__all__ = ["RESULT_NOT_DUE", "RESULT_NOT_PRIVATE", "AlertResult", "run_alert"]
