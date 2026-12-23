"""The publish step of the task job: step 3 of 3 (#10747).

Code, not the model, makes every write of a `TaskReply`, with the App token of the permission set
`CONST_GITHUB_APP_TASK_TOKEN_PERMISSIONS` (the caller scopes it). The text is masked first. The
step writes the evidence comment with the job marker, so a rerun adds no second one, then each
action up to the cap, then closes the item (`answered`) or returns it to New (`partly`,
`cannot_answer`). It uses the writers of the store that intake and `devops roadmap return` use.
A failure after a partial write leaves the marks: the comment key, the marker in a filed issue and
the closed state, so the next run resumes and repeats nothing.
"""

from __future__ import annotations

import hashlib
import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from devops_cli.config.constants import (
    CONST_GITHUB_COMMENT_MAX_CHARS,
    CONST_ROADMAP_SOURCE_AGENT_LABEL,
    CONST_ROADMAP_TASK_UPDATE_END_MARKER,
    CONST_ROADMAP_TASK_UPDATE_START_MARKER,
)
from devops_cli.exceptions import ValidationError
from devops_cli.github.repo_ref import RepoRef
from devops_cli.roadmap.body_hash import (
    close_blocks_before_markers,
    close_open_block,
    job_block_bounds,
)
from devops_cli.roadmap.status_sync import StatusFacts, write_status
from devops_cli.roadmap.stores.comment_registry import (
    CommentJob,
    CommentKind,
    CommentTarget,
    JobComment,
)
from devops_cli.roadmap.stores.store import CloseReason, GitHubState
from devops_cli.roadmap.task_agent import ActionKind, TaskAction, TaskReply, TaskVerdict
from devops_cli.security.sanitizer import redact_text

if TYPE_CHECKING:
    from devops_cli.roadmap.stores.store import RoadmapStore

logger = logging.getLogger(__name__)

_JOB: Final[str] = "task"
# Room for the job marker, the key line and the notes that the step adds to a comment.
_OVERHEAD: Final[int] = 1500
_ARTIFACT_HEAD_CHARS: Final[int] = 4000
_RETURNED: Final[StatusFacts] = StatusFacts(needs_refine=True)


@dataclass(frozen=True)
class TaskPublish:
    """What one publish made: the comment URL, the actions made, the actions skipped, and
    whether the item closed or returned."""

    comment_url: str | None
    made: int
    skipped: int
    closed: bool
    returned: bool


def _evidence(reply: TaskReply) -> str:
    """The masked text of the evidence comment: the finding and its sources."""
    lines = ["## Finding", "", redact_text(reply.finding.strip())]
    if reply.sources:
        lines += ["", "## Sources", *(f"- {redact_text(source)}" for source in reply.sources)]
    return "\n".join(lines)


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


def _action_marker(number: int, index: int) -> str:
    return f"<!-- task-action item={number} index={index} -->"


def _file_issue(store: RoadmapStore, number: int, index: int, action: TaskAction) -> bool:
    """File the issue of `action` once. Intake places it, as it places any issue of an agent. A
    filed issue holds the marker of its action, so a rerun finds it and files no second one."""
    marker = _action_marker(number, index)
    if any(marker in issue.body for issue in store.issues()):
        return False
    body = f"{marker}\n{redact_text(action.body)}\n\nFiled by the task job from #{number}."
    store.create_issue(redact_text(action.title), body, labels=(CONST_ROADMAP_SOURCE_AGENT_LABEL,))
    return True


def _with_update_section(body: str, text: str) -> str:
    """`body` with its marked update section replaced by `text`, or with a marked update section
    at its end when no pair of HTML-block markers delimits one. The old body stays unchanged
    before the section, and a rerun keeps one section of the issue."""
    block = (
        f"{CONST_ROADMAP_TASK_UPDATE_START_MARKER}\n{text}\n{CONST_ROADMAP_TASK_UPDATE_END_MARKER}"
    )
    body = close_blocks_before_markers(body)
    bounds = job_block_bounds(
        body, CONST_ROADMAP_TASK_UPDATE_START_MARKER, CONST_ROADMAP_TASK_UPDATE_END_MARKER
    )
    if bounds is None:
        return f"{close_open_block(body.rstrip())}\n\n{block}" if body.strip() else block
    start, end = bounds
    return f"{body[:start]}{block}{body[end:]}"


def _run_action(store: RoadmapStore, number: int, index: int, action: TaskAction) -> bool | None:
    """Make one action: True when it wrote, False when an earlier run made it, None when it is
    invalid and nothing was written."""
    if action.kind is ActionKind.COMMENT:
        posted = store.job_comment(
            CommentTarget.issue(number),
            JobComment(
                job=CommentJob.TASK,
                key=f"task-{number}-action-{index}",
                kind=CommentKind.EVENT,
                body=redact_text(action.body),
                facts={"item": number, "action": index},
            ),
        )
        return posted.posted
    if action.kind is ActionKind.FILE_ISSUE:
        return _file_issue(store, number, index, action)
    target = store.issue(action.number, fresh=True)
    if target is None or target.pull_request:
        logger.warning("The task action %s names #%s, which is no issue.", index, action.number)
        return None
    store.write_issue_body(
        action.number, _with_update_section(target.body, redact_text(action.body))
    )
    return True


def publish_task(
    store: RoadmapStore,
    repo: str,
    number: int,
    reply: TaskReply,
    *,
    max_actions: int,
    artifact: Callable[..., str] | None = None,
) -> TaskPublish:
    """Write the reply for item `number`: the evidence comment, the first `max_actions` actions,
    then the close or the return."""
    if artifact is None:
        from devops_cli.store.artifacts import publish_artifact

        artifact = publish_artifact
    skipped = max(0, len(reply.actions) - max_actions)
    text = _fitted(_evidence(reply), repo=repo, number=number, artifact=artifact)
    if skipped:
        text += (
            f"\n\nThe cap of actions is {max_actions}: {skipped} proposed action(s) were skipped."
        )
    posted = store.job_comment(
        CommentTarget.issue(number),
        JobComment(
            job=CommentJob.TASK,
            key=f"task-{number}",
            kind=CommentKind.EVENT,
            body=text,
            facts={"item": number},
        ),
    )
    made = 0
    for index, action in enumerate(reply.actions[:max_actions]):
        outcome = _run_action(store, number, index, action)
        made += bool(outcome)
        skipped += outcome is None
    item = store.item(number)
    issue = store.issue(number)
    closed = returned = False
    if reply.verdict is TaskVerdict.ANSWERED:
        if issue is not None and issue.state is GitHubState.OPEN:
            store.close(number, CloseReason.COMPLETED)
        closed = True
    elif item is not None:
        write_status(store, item, _RETURNED)
        returned = True
    return TaskPublish(
        comment_url=posted.url, made=made, skipped=skipped, closed=closed, returned=returned
    )


__all__ = ["TaskPublish", "publish_task"]
