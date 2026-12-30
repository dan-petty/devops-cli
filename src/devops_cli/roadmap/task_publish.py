"""The publish step of the task job: step 3 of 3 (#10747).

Code, not the model, makes every write of a `TaskReply`, with the App token of the permission set
`CONST_GITHUB_APP_TASK_TOKEN_PERMISSIONS` (the caller scopes it). The text is masked first. The
step writes the evidence comment with the job marker, so a rerun adds no second one, then each
action up to the cap, then closes the item (`answered`) or returns it to New (`partly`,
`cannot_answer`). It uses the writers of the store that intake and `devops roadmap return` use. The
comment holds the text of each action that the step cannot make, and the item then stays open.

Each run has an id of its own, and each comment and issue of the run holds it (#11368). A transient
fault is tried again in the same process with the same id, so a write that landed is not made again.
A later run has another reply and another id, so it writes its own comment and issues and never mixes
with this one. A return records the hash of the text that the run read, so the same text is not due
again. When a person took the item or changed its Status during the run, the step writes the comment
and the actions, and leaves the state of the item as it is (ADR 0042). `record_stop` does the same
for a run with no reply.
"""

from __future__ import annotations

import hashlib
import logging
import re
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from functools import partial
from itertools import batched
from typing import TYPE_CHECKING, Final
from uuid import uuid4

from tenacity import Retrying, retry_if_exception, stop_after_attempt, wait_exponential

from devops_cli.config.constants import (
    CONST_GITHUB_COMMENT_MAX_CHARS,
    CONST_ROADMAP_SOURCE_AGENT_LABEL,
    CONST_ROADMAP_STATUS_NEW,
    CONST_ROADMAP_TASK_UPDATE_END_MARKER,
    CONST_ROADMAP_TASK_UPDATE_START_MARKER,
)
from devops_cli.core import clock
from devops_cli.exceptions import RoadmapItemChangedError, ValidationError
from devops_cli.github.repo_ref import RepoRef
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.body_hash import (
    close_blocks_before_markers,
    job_block_bounds,
)
from devops_cli.roadmap.claim import claim_labels
from devops_cli.roadmap.failure import is_transient_fault
from devops_cli.roadmap.status_sync import StatusFacts, write_status
from devops_cli.roadmap.stores.comment_registry import (
    CommentJob,
    CommentKind,
    CommentTarget,
    JobComment,
)
from devops_cli.roadmap.stores.store import (
    CloseReason,
    GitHubState,
    Item,
    TaskRecordKey,
    closed_body,
)
from devops_cli.roadmap.task_agent import ActionKind, TaskAction, TaskReply, TaskVerdict
from devops_cli.roadmap.task_due import task_action_marker, task_text_hash
from devops_cli.security.sanitizer import redact_text

if TYPE_CHECKING:
    from devops_cli.roadmap.stores.store import RoadmapStore

logger = logging.getLogger(__name__)

_JOB: Final[str] = "task"
# Room for the job marker, the key line and the notes that the step adds to a comment.
_OVERHEAD: Final[int] = 1500
_ARTIFACT_HEAD_CHARS: Final[int] = 4000
_RETURNED: Final[StatusFacts] = StatusFacts(needs_refine=True)
# One write gets 4 tries, with waits of 10, 20 and 40 seconds. When no request waited for a full
# request window, the time limit of the run leaves the time for a publish whose 8 writes all wait that
# long (tests/k8s/test_roadmap_task_template.py).
_WRITE_ATTEMPTS: Final[int] = 4
_WRITE_FIRST_WAIT_SECONDS: Final[int] = 10
# The line above the text of one task item in the update section of an issue. The web editor of
# GitHub writes CRLF line ends, and any account can write such a line in its issue, so the length of
# the number has a limit.
_ENTRY: Final[re.Pattern[str]] = re.compile(
    r"^<!-- task-update item=(\d{1,10}) -->[ \t\r]*$", re.MULTILINE
)


@dataclass(frozen=True)
class TaskPublish:
    """What one publish made: the comment URL, the actions made, the actions skipped, and
    whether the item closed or returned."""

    comment_url: str | None
    made: int
    skipped: int
    closed: bool
    returned: bool


@dataclass(frozen=True)
class _Proposal:
    """One action of the reply, its place in the reply, and why the step does not make it."""

    index: int
    action: TaskAction
    refusal: str | None = None


def _public(text: str) -> str:
    """`text` of the model as the step writes it: masked, and with no HTML comment, because each
    marker and each record of a job is one."""
    return redact_text(text).replace("<!--", "&lt;!--")


def _evidence(reply: TaskReply, left: Sequence[_Proposal]) -> str:
    """The text of the evidence comment: the finding, its sources, and each action of `left` with
    the reason that the step does not make it."""
    lines = ["## Finding", "", _public(reply.finding.strip())]
    if reply.sources:
        lines += ["", "## Sources", *(f"- {_public(source)}" for source in reply.sources)]
    if left:
        lines += ["", "## Proposed actions that the job did not make"]
    for proposal in left:
        action = proposal.action
        named = [f"#{action.number}"] if action.number else []
        named += [_public(action.title)] if action.title else []
        head = " ".join([f"`{action.kind.value}`", *named])
        lines += ["", f"**{head}**: {proposal.refusal}", "", _public(action.body.strip())]
    return "\n".join(lines)


def _merged_updates(actions: Iterable[TaskAction]) -> list[TaskAction]:
    """`actions` with the `update_issue` actions of one issue joined in the first of them: a task
    item has one entry in the update section of an issue."""
    kept: list[TaskAction] = []
    places: dict[int, int] = {}
    for action in actions:
        if action.kind is ActionKind.UPDATE_ISSUE and action.number in places:
            place = places[action.number]
            joined = f"{kept[place].body}\n\n{action.body}"
            kept[place] = kept[place].model_copy(update={"body": joined})
            continue
        if action.kind is ActionKind.UPDATE_ISSUE:
            places[action.number] = len(kept)
        kept.append(action)
    return kept


def _proposals(
    store: RoadmapStore, actions: Iterable[TaskAction], max_actions: int
) -> list[_Proposal]:
    """Each action with the reason that the step does not make it, or None for the first
    `max_actions` that it can make. An update needs an open issue."""
    found: list[_Proposal] = []
    for index, action in enumerate(_merged_updates(actions)):
        refusal = None
        if action.kind is ActionKind.UPDATE_ISSUE:
            target = tried(partial(store.issue, action.number, fresh=True))
            if target is None or target.pull_request:
                refusal = "it names no issue."
            elif target.state is not GitHubState.OPEN:
                refusal = "the issue is closed."
        if refusal is None and sum(p.refusal is None for p in found) >= max_actions:
            refusal = f"the cap of actions is {max_actions}."
        found.append(_Proposal(index, action, refusal))
    return found


def _fitted(
    text: str,
    *,
    repo: str,
    number: int,
    artifact: Callable[..., str],
) -> str:
    """`text` when it fits in one comment. Else its head with the key of the artifact that holds
    all of it, or with the note that the text is cut when artifacts are off."""
    budget = CONST_GITHUB_COMMENT_MAX_CHARS - _OVERHEAD
    if len(text) <= budget:
        return text
    name = f"task-{hashlib.sha256(text.encode()).hexdigest()[:12]}.md"
    try:
        key = artifact(text, repo=RepoRef(repo), job=_JOB, item=f"issue-{number}", name=name)
    except ValidationError as exc:
        logger.warning("The task report of #%s is cut: %s", number, exc)
        head = text[: budget - 300].rstrip()
        return (
            f"{head}\n\nThe report is cut here: artifacts are off or refuse this job, "
            "so the full report is not kept."
        )
    head = text[:_ARTIFACT_HEAD_CHARS].rstrip()
    return f"{head}\n\nThe report is cut here. Full report: `devops store get artifacts {key}`"


def tried[T](write: Callable[[], T]) -> T:
    """The result of `write`, tried again on a transient fault or a change of the item during the
    write. The reply is in the memory of this process only, and a new pod gets another one."""
    retrying = Retrying(
        retry=retry_if_exception(
            lambda exc: is_transient_fault(exc) or isinstance(exc, RoadmapItemChangedError)
        ),
        stop=stop_after_attempt(_WRITE_ATTEMPTS),
        wait=wait_exponential(multiplier=_WRITE_FIRST_WAIT_SECONDS),
        sleep=clock.sleep,
        reraise=True,
    )
    return retrying(write)


def _run_id() -> str:
    """The id of one run in its comments and issues. The body of the item holds no count of runs,
    because a person can replace the whole body."""
    return uuid4().hex[:12]


def _as_read(live: Item, read: Item) -> bool:
    """Whether item `live` is still for the job to close or to return: open, with no claim, and
    with the Status that the run read or the Status that the job writes."""
    return (
        live.state is GitHubState.OPEN
        and live.owner is None
        and not claim_labels(live.labels)
        and live.status in (read.status, CONST_ROADMAP_STATUS_NEW)
    )


def _post(store: RoadmapStore, number: int, run: str, text: str) -> str | None:
    """Write the one comment of run `run` on item `number`, and give its URL."""
    return store.job_comment(
        CommentTarget.issue(number),
        JobComment(
            job=CommentJob.TASK,
            key=f"task-{number}",
            kind=CommentKind.EVENT,
            body=text,
            facts={"item": number, "run": run},
        ),
    ).url


def _close(store: RoadmapStore, read: Item) -> bool:
    """Close item `read` as completed. False when a person changed its state or its text, or gave it
    an open sub-issue, since the run read it. The hash of an earlier run goes first, so the item is due when a person reopens
    it."""
    live = store.item(read.number, fresh=True)
    if live is None or not _as_read(live, read):
        return live is not None and live.state is GitHubState.CLOSED
    if live.is_tracker or task_text_hash(live.body) != task_text_hash(read.body):
        return False
    if live.job_record.get(TaskRecordKey.BODY_HASH):
        store.set_marks(live, {TaskRecordKey.BODY_HASH: None})
    store.close(read.number, CloseReason.COMPLETED)
    return True


def _return_item(store: RoadmapStore, read: Item) -> bool:
    """Return item `read` to New, with the hash of the text that the run read. False when a person
    changed it since then."""
    live = store.item(read.number, fresh=True)
    if live is None or not _as_read(live, read):
        return False
    write_status(store, live, _RETURNED, marks={TaskRecordKey.BODY_HASH: task_text_hash(read.body)})
    return True


def _file_issue(store: RoadmapStore, number: int, index: int, action: TaskAction, run: str) -> bool:
    """File the issue of `action` once. Intake places it, as it places any issue of an agent. A
    filed issue holds the marker of its action, so a new try finds it and files no second one. The
    store reads the listing again after a create that failed."""
    marker = task_action_marker(number, index, run)
    if any(marker in issue.body for issue in store.issues()):
        return False
    body = f"{marker}\n{_public(action.body)}\n\nFiled by the task job from #{number}."
    store.create_issue(_public(action.title), body, labels=(CONST_ROADMAP_SOURCE_AGENT_LABEL,))
    return True


def _with_update_section(body: str, number: int, text: str) -> str:
    """`body` with `text` as the entry of task item `number` in its marked update section, which
    goes at the end when no pair of HTML-block markers delimits one. The entry replaces the one of
    an earlier run of the item. The entries of other items, the text above the first entry and the
    old body stay."""
    start_marker, end_marker = (
        CONST_ROADMAP_TASK_UPDATE_START_MARKER,
        CONST_ROADMAP_TASK_UPDATE_END_MARKER,
    )
    body = close_blocks_before_markers(body)
    bounds = job_block_bounds(body, start_marker, end_marker)
    held = (
        "" if bounds is None else body[bounds[0] + len(start_marker) : bounds[1] - len(end_marker)]
    )
    head, *parts = _ENTRY.split(held)
    entries = {int(item): kept.strip() for item, kept in batched(parts, 2, strict=True)}
    entries[number] = text.strip()
    written = [f"<!-- task-update item={item} -->\n{kept}" for item, kept in entries.items()]
    inner = "\n\n".join([head.strip(), *written] if head.strip() else written)
    block = f"{start_marker}\n{inner}\n{end_marker}"
    if bounds is None:
        return f"{closed_body(body).rstrip()}\n\n{block}" if body.strip() else block
    return f"{body[: bounds[0]]}{block}{body[bounds[1] :]}"


def _run_action(
    store: RoadmapStore, number: int, index: int, action: TaskAction, run: str
) -> bool | None:
    """Make one action: True when it wrote, False when an earlier try made it, None when it is
    invalid and nothing was written."""
    if action.kind is ActionKind.COMMENT:
        posted = store.job_comment(
            CommentTarget.issue(number),
            JobComment(
                job=CommentJob.TASK,
                key=f"task-{number}-action-{index}",
                kind=CommentKind.EVENT,
                body=_public(action.body),
                facts={"item": number, "action": index, "run": run},
            ),
        )
        return posted.posted
    if action.kind is ActionKind.FILE_ISSUE:
        return _file_issue(store, number, index, action, run)
    # Fresh read: rewrite the body of the target issue as it is now.
    target = store.issue(action.number, fresh=True)
    if target is None or target.pull_request:
        logger.warning("The task action %s names #%s, which is no issue.", index, action.number)
        return None
    store.write_issue_body(
        action.number, _with_update_section(target.body, number, _public(action.body))
    )
    return True


def publish_task(
    store: RoadmapStore,
    repo: str,
    item: Item,
    reply: TaskReply,
    *,
    max_actions: int,
    artifact: Callable[..., str] | None = None,
) -> TaskPublish:
    """Write the reply for `item`, as the run read it: the evidence comment, the first `max_actions`
    actions, then the close or the return. An answer closes the item only when each action was
    made. An edit during the run makes the item due again."""
    if artifact is None:
        from devops_cli.store.artifacts import publish_artifact

        artifact = publish_artifact
    number, run = item.number, _run_id()
    proposals = _proposals(store, reply.actions, max_actions)
    left = [proposal for proposal in proposals if proposal.refusal is not None]
    text = _fitted(_evidence(reply, left), repo=repo, number=number, artifact=artifact)
    comment_url = tried(lambda: _post(store, number, run, text))
    made, skipped = 0, len(left)
    for proposal in proposals:
        if proposal.refusal is None:
            outcome = tried(
                partial(_run_action, store, number, proposal.index, proposal.action, run)
            )
            made += bool(outcome)
            skipped += outcome is None
    answered = reply.verdict is TaskVerdict.ANSWERED and not skipped
    closed = answered and tried(lambda: _close(store, item))
    returned = not closed and tried(lambda: _return_item(store, item))
    return TaskPublish(
        comment_url=comment_url, made=made, skipped=skipped, closed=closed, returned=returned
    )


def record_stop(store: RoadmapStore, item: Item, reason: str) -> None:
    """Record a run of `item` that ended with no reply: one comment with the masked reason, and the
    return to New. No finding and no action stands, and the same text starts no second run."""
    text = MESSAGES.roadmap.task_stopped.format(reason=_public(reason.strip()) or "unknown")
    run = _run_id()
    tried(lambda: _post(store, item.number, run, text))
    tried(lambda: _return_item(store, item))


__all__ = ["TaskPublish", "publish_task", "record_stop", "tried"]
