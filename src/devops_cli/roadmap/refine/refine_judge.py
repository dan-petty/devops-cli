"""The review of refine's proposal for an item that a bot opened (#3502).

The Service App and the workflows of the repository open items that no person wrote, so refine
sets such an item Ready only when a review approves the issue and the proposal. The review is the
verification pass of the stage job (`stage_verify`) with the task `ai.tasks.refine_review`:
it gets the issue and the proposal, and an agent run with the tools `search_code`, `list_files` and
`read_file` checks the claims of the proposal in the repository, within a budget of its own
(`CONST_ROADMAP_REFINE_JUDGE_MAX_REQUESTS`, `CONST_ROADMAP_REFINE_JUDGE_MAX_TOOL_CALLS`, #9194). A
review that spends its budget gives no verdict and approves no item. An open finding, a blocker or
a major finding (#5411) of one of `JUDGE_OPEN_TYPES` or a placeholder, that quotes a text of its
input, refuses the item. A minor or a nit finding refuses no item. A refusal keeps the item New and is
a job failure of refine: the next round refines the item again with the findings, until the limit
of tries (#4798). An approval is recorded in the
job record of the item (`RefineRecordKey.JUDGE`), and the stage job, the implement job and the
alternatives job take the item only with it.

The review is a model, so text in the item can mislead it: it is no security control. The login of
the author is (`trust`).

A unit with more than one usable proposal takes one of them first, by one model call with no tool
(`choose_proposal`, #11390). The review then judges that one.
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

from pydantic import Field
from pydantic_ai import UsageLimits
from pydantic_ai.models import Model

from devops_cli.ai.client.models import (
    AgentLimitReachedError,
    AIClientError,
    OutputTokenLimitError,
    ReplyRejectedError,
    StructuredOutputValidationError,
)
from devops_cli.ai.client.structured import StructuredReply
from devops_cli.ai.task_loader import load_task_prompt
from devops_cli.config.constants import (
    CONST_ROADMAP_REFINE_JUDGE_MAX_REQUESTS,
    CONST_ROADMAP_REFINE_JUDGE_MAX_TOOL_CALLS,
)
from devops_cli.config.settings import load_settings
from devops_cli.docs.path_collector import url_scheme
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.agent_run import RunTrace, StopReason
from devops_cli.roadmap.body_hash import extract_section_and_outside, hash_text
from devops_cli.roadmap.failure import StepName, failure_class_of
from devops_cli.roadmap.job_result import RoadmapJob, attempt_context, log_job_result
from devops_cli.roadmap.pull_form import ReplyText
from devops_cli.roadmap.refine.refine_investigation import (
    InvestigationStopped,
    InvestigationTools,
    investigate,
    task_window,
)
from devops_cli.roadmap.stage.stage_eval_cases import DefectType
from devops_cli.roadmap.stage.stage_pull_files import (
    PullReads,
    PullRequestFiles,
    named_pull_requests,
    pull_request_files,
)
from devops_cli.roadmap.stage.stage_verify import (
    Finding,
    Verification,
    VerificationInput,
    cited_files,
    finding_line,
    open_findings,
    verify,
)
from devops_cli.roadmap.stores.store import IssueComment, Item, JudgeVerdict, RefineRecordKey

if TYPE_CHECKING:
    from devops_cli.ai.client import LLMClient
    from devops_cli.roadmap.git_blob import BlobReader
    from devops_cli.roadmap.refine.refine import (
        CannotBuild,
        RefinementProposal,
        RoundDecision,
        RoundInput,
    )
    from devops_cli.roadmap.stage.stage import StageClient
    from devops_cli.security.code_scanning import CodeScanningAlert

logger = logging.getLogger(__name__)

TOOLSET_JUDGE: Final[str] = "judge"
"""The toolset label of the tool calls of the review in `devops_cli_roadmap_tool_calls_total` (#9194)."""

# The open types of this review (#3039, #8182). A proposal of refine holds no task group and
# no verify command, so a `missing_path`, `task_order`, `verify_form` or `criterion_dropped`
# finding on it is advice and refuses no item (#3448).
JUDGE_OPEN_TYPES: Final[frozenset[DefectType]] = frozenset(
    {
        DefectType.FALSE_PREMISE,
        DefectType.IGNORES_EXISTING_CODE,
        DefectType.SPEC_DELTA_WRONG,
    }
)
_LINE_RANGE_RE: Final[re.Pattern[str]] = re.compile(r":\d+(?:-\d+)?$")
_REFINE_REVIEW_EXTRA_RULES: Final[str] = """
Refine review additions:
- You have `search_code`, `list_files` and `read_file` tools to inspect the repository at the round's commit. Use them to verify claims in `plan` (`key_questions`, `block_paths`, acceptance criteria) and `cannot_build` (`reason`, `evidence`) even when `files` shows only the start of a file or leaves a file out. A path that the commit does not hold gives an empty answer: this is normal for a path that the plan proposes to create, not an error.
- When `plan` includes a decision in `key_questions` that rejects an option stated in the issue body or required by an ADR in force (listed under `ADRs in force`), and that decision names neither the body line nor the ADR with a reason, report an open `false_premise` finding (`where`: `part="proposal"`, `section="key_questions"`).
- When `plan` is a `cannot_build` verdict (`cannot_build: true`), check `reason` and `evidence` against the issue and repository with `search_code` and `read_file`; report any claim contradicted by repository contents or existing code as an open `false_premise` or `ignores_existing_code` finding (`where`: `part="proposal"`, `section="reason"` or `"evidence"`).
""".strip()


def _cited_proposal_names(proposal: RefinementProposal | None) -> list[str]:
    """Return unique repository file paths cited by `block_paths` and `key_questions` sources."""
    if proposal is None:
        return []
    raw_entries = [
        *proposal.block_paths,
        *(src for answer in proposal.key_questions for src in answer.sources),
    ]
    names: dict[str, None] = {}
    for entry in raw_entries:
        cleaned = entry.strip()
        if not cleaned or url_scheme(cleaned) in {"http", "https", None}:
            continue
        path = _LINE_RANGE_RE.sub("", cleaned)
        if path:
            names.setdefault(path, None)
    return list(names)


def _run_review_with_tools(
    model: Model,
    given: VerificationInput,
    source: Path,
    *,
    sha: str,
    repo: str,
) -> tuple[list[Finding], tuple[str, ...]]:
    """Run the refine review as an investigation with repository read tools and a budget of its
    own (#8934, #9194). A review that stops with no reply raises, so it approves no item."""
    tools = InvestigationTools(source=source, sha=sha, web=False)
    instructions = f"{given.system()}\n\n{_REFINE_REVIEW_EXTRA_RULES}"
    trace = RunTrace(row="refine")
    outcome = investigate(
        model,
        instructions,
        given.text(),
        tools,
        Verification,
        limits=UsageLimits(
            request_limit=CONST_ROADMAP_REFINE_JUDGE_MAX_REQUESTS,
            tool_calls_limit=CONST_ROADMAP_REFINE_JUDGE_MAX_TOOL_CALLS,
        ),
        output_retries=1,
        trace=trace,
        window=task_window("refine_review"),
        row="refine",
        toolset=TOOLSET_JUDGE,
        record_metrics=True,
        request_type="judge",
        stage="refine",
        name="refine_judge",
    )
    if isinstance(outcome, InvestigationStopped):
        reason = outcome.stop_reason or MESSAGES.roadmap.run_stop_reason.format(
            error=outcome.reason, message=outcome.message
        )
        message = MESSAGES.roadmap.refine_judge_stopped.format(
            number=given.number, repo=repo, reason=reason
        )
        logger.warning(message)
        raise stopped_error(outcome, message, task="refine_review")
    return list(outcome.findings), tuple(trace.tool_answers)


def stopped_error(outcome: InvestigationStopped, message: str, *, task: str) -> AIClientError:
    """Map a stopped review run of the task `task` to a typed `AIClientError` with step `judge`."""
    cause = outcome.cause.reason
    if (
        cause in (StopReason.BUDGET_EXHAUSTED, StopReason.WINDOW_STARVED)
        or outcome.reason == "UsageLimitExceeded"
    ):
        return AgentLimitReachedError(
            message, limit=outcome.cause.detail, step=StepName.JUDGE.value
        )
    if outcome.schema_broken or cause in (
        StopReason.OUTPUT_RETRIES_EXHAUSTED,
        StopReason.TEXT_REPLY,
        StopReason.INVALID_ARGUMENTS,
    ):
        return StructuredOutputValidationError(
            message, stop_reason=cause.value, step=StepName.JUDGE.value
        )
    if cause is StopReason.OUTPUT_LIMIT:
        return OutputTokenLimitError(
            message,
            limit=load_settings().ai.for_task(task).max_tokens,
            step=StepName.JUDGE.value,
        )
    return AIClientError(message, step=StepName.JUDGE.value)


def proposal_body_hash(proposal_body: str) -> str:
    """Return the SHA-256 hex digest recorded on a `refine_judge` result line (#5905)."""
    return hash_text(proposal_body)


def log_judge_result(
    repo: str,
    item_number: int,
    verdict: JudgeVerdict,
    *,
    round_num: int,
    findings: int,
    proposal_body: str,
    finding: str | None = None,
) -> None:
    """Log one `refine_judge` result line with its round, open findings, proposal `body_hash`,
    and the leading rule of the first open finding on a refusal (#5905, #9899)."""
    names = {"body_hash": proposal_body_hash(proposal_body)}
    if finding is not None:
        names["finding"] = finding
    log_job_result(
        RoadmapJob.REFINE_JUDGE,
        repo,
        item_number,
        verdict.value,
        counts={"round": round_num, "findings": findings},
        names=names,
    )


def _execute_review(
    client_of: Callable[[], StageClient | Any],
    given: VerificationInput,
    source: Path,
    *,
    sha: str,
    repo: str,
    item_number: int,
    round_num: int,
) -> tuple[list[Finding], VerificationInput]:
    """Execute one review call, logging a `refine_judge` error line on `AIClientError`."""
    try:
        client = client_of()
        if isinstance(client, Model):
            raw_findings, reads = _run_review_with_tools(client, given, source, sha=sha, repo=repo)
            if reads:
                given = given.with_reads((*given.reads, *reads))
        else:
            raw_findings = verify(client, given)
    except AIClientError as exc:
        if exc.step is None:
            exc.step = StepName.JUDGE.value
        reviewed_body = json.dumps(given.payload(), sort_keys=True)
        log_job_result(
            RoadmapJob.REFINE_JUDGE,
            repo,
            item_number,
            "error",
            failure=failure_class_of(exc),
            counts={"round": round_num, "findings": 0},
            names={"body_hash": proposal_body_hash(reviewed_body)},
        )
        raise
    return raw_findings, given


def _is_approved(item: Item, *, unchanged: bool, cannot_build: CannotBuild | None) -> bool:
    """Whether the job record of `item` holds an approval that still stands, so no review runs."""
    return (
        cannot_build is None
        and unchanged
        and item.job_record.get(RefineRecordKey.JUDGE) == JudgeVerdict.APPROVED.value
    )


def _judge_body(
    body: str,
    alert: CodeScanningAlert | None,
    replies: Sequence[IssueComment],
    adr_index: str | None,
) -> str:
    """The issue text that the review reads: `body` outside refine's section, then the alert, the
    trusted replies and the index of the ADRs in force."""
    judge_body = extract_section_and_outside(body)[0]
    if alert is not None and alert.rule_description and alert.rule_description not in judge_body:
        judge_body = (
            f"{judge_body}\n\n### Code-scanning alert {alert.number}\n\n"
            f"- Rule: {alert.rule_id}\n"
            f"- Description: {alert.rule_description}\n"
            f"- Severity: {alert.severity}\n"
            f"- Path: {alert.path}\n"
        )
    judge_body += "".join(
        f"\n\n### Trusted reply\n\n{reply.body}" for reply in replies if reply.body
    )
    return f"{judge_body}\n\n{adr_index}" if adr_index else judge_body


def _plan_data(
    proposal: RefinementProposal | None, cannot_build: CannotBuild | None
) -> dict[str, Any]:
    """The plan that the review reads: the proposal, or the verdict that the item cannot be
    built."""
    if cannot_build is not None:
        return {
            "cannot_build": True,
            "reason": cannot_build.reason,
            "evidence": cannot_build.evidence,
            **({"agent_command": cannot_build.agent_command} if cannot_build.agent_command else {}),
        }
    return {} if proposal is None else proposal.model_dump(mode="json")


def judge_pull_files(
    item: Item,
    body: str,
    proposal: RefinementProposal | None,
    source: Path,
    *,
    unchanged: bool,
    repo: str,
    sha: str,
    pull_reads: Callable[[], PullReads],
    cannot_build: CannotBuild | None = None,
    alert: CodeScanningAlert | None = None,
    replies: Sequence[IssueComment] = (),
    files: BlobReader | None = None,
) -> dict[int, PullRequestFiles]:
    """The files of each pull request that the input of the review names (#3447). This is the one
    read of GitHub that the review needs, so it runs before `judge`, which has the model key and
    sends no request to GitHub (#10265)."""
    if _is_approved(item, unchanged=unchanged, cannot_build=cannot_build):
        return {}
    from devops_cli.roadmap.refine.refine import _collect_adr_index

    judge_body = _judge_body(body, alert, replies, _collect_adr_index(source, sha, files=files))
    plan = json.dumps(_plan_data(proposal, cannot_build), sort_keys=True)
    numbers = named_pull_requests((judge_body, plan))
    if not numbers:
        return {}
    return pull_request_files(source, repo, numbers, pull_reads, operation="roadmap.refine.judge")


class ProposalChoice(StructuredReply):
    """The reply of the comparison of proposals: the reason, which the model gives first so that it
    decides after it, and the number of the proposal run (#11390)."""

    reason: ReplyText
    run: int = Field(ge=1)


def choose_proposal(
    client: LLMClient | Any, round_: RoundInput, decisions: Mapping[int, RoundDecision]
) -> int:
    """The proposal run of `decisions` that answers the item best, by one model call (#11390). The
    model reads the issue as the review reads it, and each proposal as the checks of code left it,
    with what holds it back. A failure is of the step `judge`, so it says nothing about the item."""
    request = {
        "number": round_.item.number,
        "title": round_.item.title,
        "body": _judge_body(round_.body, round_.alert, round_.comments, None),
        "proposals": [
            {
                "run": run,
                "proposal": _plan_data(
                    None if decision.cannot_build else decision.proposal, decision.cannot_build
                ),
                "open_questions": decision.open_questions,
                "blocked_by": list(decision.blockers),
            }
            for run, decision in decisions.items()
        ],
    }
    try:
        choice = client.chat_structured(
            load_task_prompt("roadmap_refine_compare.md"),
            json.dumps(request, ensure_ascii=False, indent=1),
            ProposalChoice,
        )
        if choice.run not in decisions:
            raise ReplyRejectedError(MESSAGES.roadmap.refine_choice_refused)
    except AIClientError as exc:
        exc.step = StepName.JUDGE.value
        raise
    return int(choice.run)


def judge(
    client_of: Callable[[], StageClient | Any],
    item: Item,
    body: str,
    proposal: RefinementProposal | None,
    source: Path,
    *,
    unchanged: bool,
    repo: str,
    sha: str | None = None,
    adr_index: str | None = None,
    cannot_build: CannotBuild | None = None,
    alert: CodeScanningAlert | None = None,
    replies: Sequence[IssueComment] = (),
    pulls: Mapping[int, PullRequestFiles] | None = None,
    files: BlobReader | None = None,
) -> tuple[JudgeVerdict, tuple[str, ...]]:
    """The verdict on `proposal` or `cannot_build` for `item`, and open findings (#3502, #8934).
    `pulls` holds the files of the pull requests that the input names (`judge_pull_files`)."""
    if _is_approved(item, unchanged=unchanged, cannot_build=cannot_build):
        return JudgeVerdict.APPROVED, ()
    if adr_index is None:
        from devops_cli.roadmap.refine.refine import _collect_adr_index

        adr_index = _collect_adr_index(source, sha or "HEAD", files=files)
    judge_body = _judge_body(body, alert, replies, adr_index)
    plan_data = _plan_data(proposal, cannot_build)

    given = VerificationInput.of(
        number=item.number,
        title=item.title,
        body=judge_body,
        plan=plan_data,
        source=source,
        pull_requests=dict(pulls or {}),
    )
    cited_names = _cited_proposal_names(proposal)
    cited_map = cited_files(source, {"groups": [{"reads": cited_names}]}) if cited_names else {}
    if cited_map:
        given = replace(given, files=cited_map)
    prior = item.job_record.get(RefineRecordKey.TRIES) or ""
    round_num = (int(prior) if prior.isdecimal() else 0) + 1
    with attempt_context():
        raw_findings, given = _execute_review(
            client_of,
            given,
            source,
            sha=sha or "HEAD",
            repo=repo,
            item_number=item.number,
            round_num=round_num,
        )
        findings = open_findings(raw_findings, given, types=JUDGE_OPEN_TYPES)
        verdict = JudgeVerdict.REFUSED if findings else JudgeVerdict.APPROVED
        reviewed_body = json.dumps(given.payload(), sort_keys=True)
        log_judge_result(
            repo,
            item.number,
            verdict,
            round_num=round_num,
            findings=len(findings),
            proposal_body=reviewed_body,
            finding=findings[0].type.value if findings else None,
        )
    return verdict, tuple(finding_line(f).removeprefix("- ") for f in findings)
