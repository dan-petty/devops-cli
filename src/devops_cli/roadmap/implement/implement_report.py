"""The GitHub writes of an implement run, which the phase `publish` makes (#3702).

The agent phase holds no App key, so it writes nothing to GitHub: it gives the data of its run in
`outcome.json`. `RunReport` makes the writes of that run from the data: the stop comment, Status
Blocked and the record of a stop, the comment of the run on the pull request, the title, the body
and the labels of the draft, and the record and Status of a run that ended at the draft. The data
comes from a file that the agent phase wrote, so `implement_phases.py` masks its text before it
reaches this module, and each renderer here masks and fences the agent text.
"""

from __future__ import annotations

import json
import textwrap
from dataclasses import dataclass, field
from typing import Any

from devops_cli.config.constants import (
    CONST_ROADMAP_IMPLEMENT_CHECK_LOG_CHARS,
    CONST_ROADMAP_IMPLEMENT_COMMENT_MARKER,
    CONST_ROADMAP_IMPLEMENT_LAST_MESSAGE_CHARS,
    CONST_ROADMAP_IMPLEMENT_REASON_CHARS,
    CONST_ROADMAP_IMPLEMENT_TRACE_REASON_CHARS,
)
from devops_cli.exceptions import (
    GitHubOperationError,
    GitHubUnauthenticatedError,
    RoadmapImplementError,
)
from devops_cli.github.session import get_github_session
from devops_cli.lang import MESSAGES
from devops_cli.output import print_muted
from devops_cli.roadmap.failure import (
    FailureAction,
    FailureClass,
    FailureEvidence,
    classify_failure,
    failure_lines,
    left_action,
)
from devops_cli.roadmap.fence import code_fence
from devops_cli.roadmap.implement.implement import ImplementTarget
from devops_cli.roadmap.implement.implement_pull import is_stage_plan_pull
from devops_cli.roadmap.job_result import JobBrain
from devops_cli.roadmap.phases.agent import AgentReport, AgentSpend
from devops_cli.roadmap.pull_labels import (
    add_pull_labels,
    declared_labels,
    remove_pull_labels,
    stale_labels,
)
from devops_cli.roadmap.stage.stage_change import safe_text
from devops_cli.roadmap.status_sync import StatusFacts, write_status
from devops_cli.roadmap.stores.comment_registry import (
    CommentJob,
    CommentKind,
    CommentTarget,
    JobComment,
    implement_run_marker,
)
from devops_cli.roadmap.stores.job_comments import post_client_job_comment
from devops_cli.roadmap.stores.store import (
    ImplementRecordKey,
    ImplementResult,
    ImplementStep,
    Item,
    RoadmapStore,
    no_item_reason,
)
from devops_cli.roadmap.title_labels import title_labels
from devops_cli.roadmap.verification_command import shown
from devops_cli.security.sanitizer import mask_secrets

# The run id of the comment on the pull request for a run that no Service started (#4070).
_MANUAL_RUN = "manual"


@dataclass(frozen=True)
class StopFacts:
    """The facts of a stop, as the agent phase gives them and `RunReport.stop` writes them: the
    step, the reason, the last message of the agent, the failed check with the end of its output,
    the repair rounds of the run, the class and the action left where the site of the stop knows
    them, and the class name of the error that stopped the run (#9275)."""

    step: ImplementStep
    reason: str
    last_message: str = ""
    check: str = ""
    check_log: str = ""
    repair_rounds: int = 0
    failure_class: FailureClass | None = None
    action_left: FailureAction | None = None
    error: str = ""


def _check_log_end(log: str) -> str:
    """The end of the output of a failed check for a comment: secrets masked, each line escaped so
    it holds no raw control character, and at most `CONST_ROADMAP_IMPLEMENT_CHECK_LOG_CHARS`
    characters (#3476). The masking reads the last four times that many: a secret that the start of
    that part splits lies in the part that the cut drops."""
    window = log[-4 * CONST_ROADMAP_IMPLEMENT_CHECK_LOG_CHARS :]
    lines = mask_secrets(window).strip().splitlines()
    text = "\n".join(shown(line, CONST_ROADMAP_IMPLEMENT_REASON_CHARS) for line in lines)
    return text[-CONST_ROADMAP_IMPLEMENT_CHECK_LOG_CHARS:]


def _trace_text(text: str) -> str:
    """`text` for the stop line of the Job log: escaped by `shown`, and with its `...` at most
    `CONST_ROADMAP_IMPLEMENT_TRACE_REASON_CHARS` characters (#9275)."""
    cap = CONST_ROADMAP_IMPLEMENT_TRACE_REASON_CHARS
    whole = shown(text, cap)
    return whole if len(whole) <= cap else shown(text, cap - len("..."))


def _check_section(check: str, log: str) -> str:
    """The first part of the stop comment: the failed check, and the end of its output when the
    stop has one. Empty when no check is known (#3476)."""
    texts = MESSAGES.roadmap
    if not check:
        return ""
    name = check.replace("`", "'")
    if not log:
        return texts.implement_comment_check.format(name=name)
    return texts.implement_comment_check_log.format(name=name, fence=code_fence(log), log=log)


@dataclass
class RunReport:
    """The data of one implement run for its GitHub writes: the item and its branch, the draft, the
    report of the agent, the spend of the earlier Jobs of the item, and what the run got of the
    project brain, which the row that reports the Job writes on its result line."""

    store: RoadmapStore
    repo: str
    target: ImplementTarget
    pull: int | None
    run: AgentReport = field(default_factory=AgentReport)
    earlier: AgentSpend = field(default_factory=AgentSpend)
    brain: JobBrain | None = None
    delivered_title: str | None = field(default=None, init=False, repr=False)

    def _record_pull(self, item: Item, pull: int) -> bool:
        return not is_stage_plan_pull(self.store, self.repo, item, pull, title=self.delivered_title)

    @property
    def number(self) -> int:
        return self.target.item.number

    def fresh(self) -> Item:
        """The item as it is now: a field write refuses an item read before an earlier write."""
        held = self.store.item(self.number)
        if held is None:
            raise RoadmapImplementError(no_item_reason(self.store.issue(self.number)))
        return held

    def spend(self) -> AgentSpend:
        """The spend of the item: the earlier Jobs and this run (#4070)."""
        return self.earlier + self.run.spend

    def _run_marks(self) -> dict[Any, str | int | None]:
        stats = self.run.tools.model_dump(exclude_none=True)
        stats["class"] = stats.pop("error_class")
        return {
            ImplementRecordKey.SPEND: self.spend().model_dump_json(),
            ImplementRecordKey.TOOLS: _json(stats),
            ImplementRecordKey.REPAIR_ROUNDS: self.run.repair_rounds,
            **self._brain_mark(),
        }

    def _brain_mark(self) -> dict[Any, str | int | None]:
        held = None if self.brain is None else self.brain.model_dump_json()
        return {ImplementRecordKey.BRAIN: held}

    # ── The comment of the run on the pull request ──

    def write_pull_comment(self, pull: int, *, stopped: str = "") -> None:
        """Write the comment of this run on the pull request: the warnings about the repository,
        and the tool calls and repair rounds of the run. A stop gives `stopped`, the line that links
        the stop comment on the issue (#3997). A run has one comment, that the second line marks
        with the run id (#4070). A Job with nothing to show writes nothing."""
        texts = MESSAGES.roadmap
        lines = [f"- {safe_text(warning)}" for warning in self.run.warnings]
        if self.run.tools.calls:
            lines.append(
                texts.implement_pull_comment_tools.format(
                    calls=self.run.tools.calls,
                    errors=self.run.tools.errors,
                    rounds=self.run.repair_rounds,
                )
            )
        body = "\n\n".join(part for part in (stopped, "\n".join(lines)) if part)
        if not body:
            return
        job_name = self.target.item.job_record.get(ImplementRecordKey.JOB) or _MANUAL_RUN
        run = implement_run_marker(job_name)
        comment = texts.implement_pull_comment.format(
            marker=CONST_ROADMAP_IMPLEMENT_COMMENT_MARKER, run=run, lines=body
        )
        client = get_github_session().client
        post_client_job_comment(
            self.repo,
            pull,
            JobComment(
                job=CommentJob.IMPLEMENT,
                key=run,
                kind=CommentKind.STATE,
                body=comment,
            ),
            client=client,
        )

    # ── The draft ──

    def delivery_metadata(self, pull: int, title: str, body: str) -> None:
        """Set the title and the body of the draft `pull` and replace its labels with the labels
        of the title (#2714, #3215). A label write that GitHub refuses gets a comment on the pull
        request and leaves the title and the body."""
        texts = MESSAGES.roadmap
        client = get_github_session().client
        before = client.get_pull(self.repo, pull)
        client.update_pull(self.repo, pull, title=title, body=body)
        self.delivered_title = title
        try:
            declared = declared_labels(self.store, ref=None)
            old = title_labels(before.title, declared)
            new = title_labels(title, declared)
            stale = list(stale_labels(before.labels, old, new))
            if new.type_label:
                for label in before.labels:
                    if label.startswith("type/") and label != new.type_label and label not in stale:
                        stale.append(label)
            add_pull_labels(self.store, pull, new.labels)
            remove_pull_labels(self.store, pull, tuple(stale))
        except GitHubUnauthenticatedError:
            raise
        except GitHubOperationError as exc:
            note = texts.implement_pull_labels_failed.format(error=exc)
            post_client_job_comment(
                self.repo,
                pull,
                JobComment(
                    job=CommentJob.IMPLEMENT,
                    key=f"labels-failed-{pull}",
                    kind=CommentKind.STATE,
                    body=f"{CONST_ROADMAP_IMPLEMENT_COMMENT_MARKER}\nlabels-failed-{pull}\n\n{note}",
                ),
                client=client,
            )

    def end_drafted(self, pull: int, sha: str) -> None:
        """End the run at the draft pull request `pull`, whose head is `sha` (#6559): record the
        result `drafted`, set Status In Review and comment the spend on the item."""
        fresh = self.fresh()
        marks: dict[Any, str | int | None] = {
            **self._run_marks(),
            ImplementRecordKey.SHA: sha,
            ImplementRecordKey.PR: str(pull) if self._record_pull(fresh, pull) else None,
            ImplementRecordKey.CHECKED_SHA: None,
            ImplementRecordKey.PUBLISHED_SHA: None,
            ImplementRecordKey.RESULT: ImplementResult.DRAFTED.value,
        }
        write_status(self.store, fresh, StatusFacts(pull_ready=True), marks=marks)
        job_key = self.target.item.job_record.get(ImplementRecordKey.JOB) or str(self.number)
        self.store.job_comment(
            CommentTarget.issue(self.number),
            JobComment(
                job=CommentJob.IMPLEMENT,
                key=job_key,
                kind=CommentKind.EVENT,
                body=MESSAGES.roadmap.implement_comment_finished.format(
                    marker=CONST_ROADMAP_IMPLEMENT_COMMENT_MARKER,
                    pull=pull,
                    **self.spend().model_dump(),
                ),
                facts={"kind": "drafted", "pull": pull, **self.spend().model_dump()},
            ),
        )

    # ── A claim and a stop ──

    def yield_to(self, owner: str, boundary: str) -> None:
        """Tell the item why the run ended: an agent or a person holds it. Nothing is pushed, and
        the Status and the owner stay as the new owner has them."""
        job_key = self.target.item.job_record.get(ImplementRecordKey.JOB) or str(self.number)
        self.store.job_comment(
            CommentTarget.issue(self.number),
            JobComment(
                job=CommentJob.IMPLEMENT,
                key=job_key,
                kind=CommentKind.EVENT,
                body=MESSAGES.roadmap.implement_comment_claimed.format(
                    marker=CONST_ROADMAP_IMPLEMENT_COMMENT_MARKER, owner=owner, boundary=boundary
                ),
                facts={"kind": "yielded", "owner": owner, "boundary": boundary},
            ),
        )
        self.store.set_marks(
            self.fresh(),
            {**self._brain_mark(), ImplementRecordKey.RESULT: ImplementResult.YIELDED.value},
        )

    def stop(self, stop: StopFacts) -> None:
        """Tell the item why the run stopped, set it Blocked, and record the step. The Job log gets
        one line with the cause, the reason masked and cut to its first line (#9275)."""
        texts = MESSAGES.roadmap
        step = texts.implement_step_names[stop.step]
        last = safe_text(mask_secrets(stop.last_message))[
            :CONST_ROADMAP_IMPLEMENT_LAST_MESSAGE_CHARS
        ]
        masked = mask_secrets(stop.reason).strip()
        reason = textwrap.indent(masked[:CONST_ROADMAP_IMPLEMENT_REASON_CHARS], "    ")
        klass = stop.failure_class or classify_failure(
            FailureEvidence(text=stop.reason, check=stop.check, log=stop.check_log)
        )
        check = shown(mask_secrets(stop.check), CONST_ROADMAP_IMPLEMENT_REASON_CHARS)
        taken = FailureAction.REPAIR if stop.repair_rounds else None
        left = stop.action_left if stop.action_left is not None else left_action(klass, taken)
        none = texts.implement_failure_trace_none
        print_muted(
            texts.implement_failure_trace.format(
                failure_class=klass.value,
                left=left.value,
                step=stop.step.value,
                check=_trace_text(mask_secrets(stop.check)) or none,
                error=_trace_text(stop.error) or none,
                reason=_trace_text(next(iter(masked.splitlines()), "")) or none,
            ),
            safe=True,
        )
        stopped = texts.implement_comment_stopped.format(
            marker=CONST_ROADMAP_IMPLEMENT_COMMENT_MARKER,
            step=step,
            check=_check_section(check, _check_log_end(stop.check_log)),
            failure=failure_lines(klass, repair_rounds=stop.repair_rounds, taken=taken, left=left),
            reason=reason,
            last=last or texts.implement_comment_last_none,
        )
        job_key = self.target.item.job_record.get(ImplementRecordKey.JOB) or str(self.number)
        posted = self.store.job_comment(
            CommentTarget.issue(self.number),
            JobComment(
                job=CommentJob.IMPLEMENT,
                key=job_key,
                kind=CommentKind.EVENT,
                body=stopped,
                facts={
                    "kind": "stopped",
                    "step": step,
                    "class": klass.value,
                    "check": check,
                },
            ),
        )
        if self.pull is not None:
            self.write_pull_comment(
                self.pull,
                stopped=texts.implement_pull_comment_stopped.format(
                    step=step, issue=self.number, url=posted.url or self.target.item.url
                ),
            )
        fresh = self.fresh()
        marks: dict[Any, str | int | None] = {
            **self._run_marks(),
            ImplementRecordKey.STOPPED: step,
            ImplementRecordKey.STOP_STEP: stop.step.value,
            ImplementRecordKey.STOP_ERROR: stop.error or None,
            ImplementRecordKey.FAILURE: klass.value,
            ImplementRecordKey.LEFT_ACTION: left.value,
            ImplementRecordKey.CHECK: check or None,
            ImplementRecordKey.REPAIR_ROUNDS: stop.repair_rounds,
        }
        if self.pull is not None and self._record_pull(fresh, self.pull):
            marks[ImplementRecordKey.PR] = str(self.pull)
        marks[ImplementRecordKey.RESULT] = ImplementResult.STOPPED.value
        write_status(self.store, fresh, StatusFacts(stopped=True), marks=marks)


def _json(value: dict[str, Any]) -> str:
    return json.dumps(value, separators=(",", ":"))


__all__ = ["RunReport", "StopFacts"]
