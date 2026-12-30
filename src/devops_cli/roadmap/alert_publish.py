"""The writes of an alert investigation: one comment and the record of the run (#12183).

Code, not the model, makes each write. It first runs each cited query again. A query that fails or
gives no data does not hold, and a `fix` with no query that holds becomes `unknown`. The step
`person` gives the issue the label `owner/human`, so no job takes it. No step closes the issue: the
quiet-alert rule of the incident step does that.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, Final

from devops_cli.config.constants import CONST_ROADMAP_OWNER_HUMAN
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.alert_agent import AlertReply, AlertRun, AlertStep, ModelUse
from devops_cli.roadmap.alert_due import alert_comment_key, recent_runs
from devops_cli.roadmap.alert_tools import AlertEvidence, EvidenceCheck, EvidenceState
from devops_cli.roadmap.claim import claim_labels
from devops_cli.roadmap.fence import code_fence
from devops_cli.roadmap.incident import sanitize_public_text
from devops_cli.roadmap.stage.stage_change import safe_text
from devops_cli.roadmap.stores.comment_registry import (
    CommentJob,
    CommentKind,
    CommentTarget,
    JobComment,
)
from devops_cli.roadmap.stores.store import GitHubState, Item, ItemField, TaskRecordKey
from devops_cli.roadmap.task_publish import tried

if TYPE_CHECKING:
    from devops_cli.roadmap.stores.store import RoadmapStore

_TEXT_CHARS: Final[int] = 3000
_LINE_CHARS: Final[int] = 600
_QUERY_CHARS: Final[int] = 1500
_MAX_SOURCES: Final[int] = 10


@dataclass(frozen=True)
class CheckedReply:
    """A reply with the second run of each of its queries, in the same order. `step` is the next
    step after the check."""

    reply: AlertReply
    checks: tuple[EvidenceCheck, ...]
    step: AlertStep


def check_reply(reply: AlertReply, check: Callable[[AlertEvidence], EvidenceCheck]) -> CheckedReply:
    """Run each cited query of `reply` again with `check`. A `fix` with no query that holds has no
    evidence, so its step is `unknown`."""
    checks = tuple(check(evidence) for evidence in reply.evidence)
    holds = any(done.state is EvidenceState.HOLDS for done in checks)
    unproven = reply.next_step is AlertStep.FIX and not holds
    return CheckedReply(reply, checks, AlertStep.UNKNOWN if unproven else reply.next_step)


def _line(text: str, limit: int = _LINE_CHARS) -> str:
    """`text` of the model on one line: masked, with no tag, no mention and no link."""
    return safe_text(sanitize_public_text(text))[:limit].rstrip()


def _evidence_lines(evidence: AlertEvidence, check: EvidenceCheck) -> list[str]:
    detail = f" ({_line(check.detail, 200)})" if check.detail else ""
    window = f"{evidence.hours:g} h to {_line(evidence.end, 40) or 'the start of the run'}"
    query = sanitize_public_text(evidence.query.strip())[:_QUERY_CHARS]
    fence = code_fence(query)
    return [
        "",
        f"- {_line(evidence.shows)}",
        f"  Source: {evidence.source.value}, {window}. Second run: **{check.state.value}**{detail}.",
        "",
        *(f"  {line}" for line in [fence, *query.splitlines(), fence]),
    ]


def _cost_line(use: ModelUse) -> str:
    cost = "not known" if use.cost_usd is None else f"about ${use.cost_usd:.2f}"
    return f"This run used {use.new:,} new tokens. Cost: {cost}."


def report(checked: CheckedReply, use: ModelUse) -> str:
    """The text of the comment."""
    reply, step = checked.reply, checked.step
    lines = ["## Cause of the alert", "", _line(reply.cause, _TEXT_CHARS), ""]
    lines.append(f"**Next step:** `{step.value}`")
    if step is not reply.next_step:
        lines += ["", "The run proposed `fix`, but none of its queries held in the second run."]
    if reply.place.strip():
        lines += ["", f"Place: {_line(reply.place)}"]
    if reply.action.strip():
        lines += ["", _line(reply.action, _TEXT_CHARS)]
    if reply.evidence:
        lines += ["", "### Evidence"]
        for evidence, check in zip(reply.evidence, checked.checks, strict=True):
            lines += _evidence_lines(evidence, check)
    if reply.sources:
        lines += ["", "### Sources", ""]
        lines += [f"- {_line(source, 300)}" for source in reply.sources[:_MAX_SOURCES]]
    lines += ["", "### Not checked", "", _line(reply.not_checked, _TEXT_CHARS) or "Not stated."]
    return "\n".join([*lines, "", _cost_line(use)])


def _marks(item: Item, episode: str, now: datetime) -> dict[TaskRecordKey, str]:
    runs = recent_runs(item.job_record.get(TaskRecordKey.ALERT_RUNS), now)
    times = " ".join([*runs, now.isoformat(timespec="seconds")])
    return {TaskRecordKey.ALERT_EPISODE: episode, TaskRecordKey.ALERT_RUNS: times}


def _post(store: RoadmapStore, number: int, episode: str, text: str) -> str | None:
    """Write the one comment of `episode` on issue `number`. A new try of the same episode finds it
    and writes no second one."""
    return store.job_comment(
        CommentTarget.issue(number),
        JobComment(
            job=CommentJob.TASK,
            key=alert_comment_key(number),
            kind=CommentKind.EVENT,
            body=text,
            facts={"item": number, "episode": episode},
        ),
    ).url


def _record(
    store: RoadmapStore, number: int, episode: str, now: datetime, *, to_person: bool = False
) -> bool:
    """Record the run on issue `number`, and give a free open issue to a person when `to_person` is
    set. Return whether the issue got the label."""
    live = store.item(number, fresh=True)
    if live is None:
        return False
    marks = _marks(live, episode, now)
    free = live.state is GitHubState.OPEN and live.owner is None and not claim_labels(live.labels)
    if to_person and free:
        store.set_field(live, ItemField.OWNER, CONST_ROADMAP_OWNER_HUMAN, marks=marks)
        return True
    store.set_marks(live, marks)
    return False


def record_run(store: RoadmapStore, item: Item, episode: str, now: datetime) -> None:
    """Record a run of the mode `shadow`: the episode and the time, and no comment."""
    tried(lambda: _record(store, item.number, episode, now))


def publish_alert(
    store: RoadmapStore,
    item: Item,
    checked: CheckedReply,
    use: ModelUse,
    *,
    episode: str,
    now: datetime,
) -> str | None:
    """Write the result for `item`: the comment, then the record of the run. Return the URL."""
    text = report(checked, use)
    url = tried(lambda: _post(store, item.number, episode, text))
    to_person = checked.step is AlertStep.PERSON
    tried(lambda: _record(store, item.number, episode, now, to_person=to_person))
    return url


def publish_stop(
    store: RoadmapStore, item: Item, run: AlertRun, *, episode: str, now: datetime
) -> str | None:
    """Write the reason of a run that ended with no reply, then the record of the run."""
    reason = _line(run.reason) or "unknown"
    text = f"{MESSAGES.roadmap.alert_stopped.format(reason=reason)}\n\n{_cost_line(run.use)}"
    url = tried(lambda: _post(store, item.number, episode, text))
    tried(lambda: _record(store, item.number, episode, now))
    return url


__all__ = [
    "CheckedReply",
    "check_reply",
    "publish_alert",
    "publish_stop",
    "record_run",
    "report",
]
