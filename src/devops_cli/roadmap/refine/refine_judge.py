"""The review of refine's proposal for an item that a bot opened (#3502).

The Service App and the workflows of the repository open items that no person wrote, so refine
sets such an item Ready only when a review approves the issue and the proposal. The review is the
verification pass of the stage job (`stage_verify`) with the task `ai.tasks.refine_review`:
it gets the issue and the proposal with no tool, and an open finding, a blocker or a major finding
(#5411) of one of `JUDGE_OPEN_TYPES` or a placeholder, that quotes a text of its input, refuses the
item. A minor or a nit finding refuses no item. A refusal keeps the item New and is
a job failure of refine: the next round refines the item again with the findings, until the limit
of tries (#4798). An approval is recorded in the
job record of the item (`RefineRecordKey.JUDGE`), and the stage job, the implement job and the
alternatives job take the item only with it.

The review is a model, so text in the item can mislead it: it is no security control. The login of
the author is (`trust`).
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Final

from devops_cli.roadmap.body_hash import extract_section_and_outside, hash_text
from devops_cli.roadmap.job_result import RoadmapJob, attempt_context, log_job_result
from devops_cli.roadmap.stage.stage_eval_cases import DefectType
from devops_cli.roadmap.stage.stage_verify import (
    VerificationInput,
    finding_line,
    open_findings,
    verify,
)
from devops_cli.roadmap.stores.store import Item, JudgeVerdict, RefineRecordKey

if TYPE_CHECKING:
    from devops_cli.roadmap.refine.refine import RefinementProposal
    from devops_cli.roadmap.stage.stage import StageClient
    from devops_cli.security.code_scanning import CodeScanningAlert

# The open types of this review (#3039). A proposal of refine holds no task group and no verify
# command, so a `task_order`, a `verify_form` or a `criterion_dropped` finding on it is advice and
# refuses no item (#3448).
JUDGE_OPEN_TYPES: Final[frozenset[DefectType]] = frozenset(
    {
        DefectType.MISSING_PATH,
        DefectType.FALSE_PREMISE,
        DefectType.IGNORES_EXISTING_CODE,
        DefectType.SPEC_DELTA_WRONG,
    }
)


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
) -> None:
    """Log one `refine_judge` result line with its round, open findings, and proposal `body_hash`."""
    log_job_result(
        RoadmapJob.REFINE_JUDGE,
        repo,
        item_number,
        verdict.value,
        counts={"round": round_num, "findings": findings},
        names={"body_hash": proposal_body_hash(proposal_body)},
    )


def judge(
    client_of: Callable[[], StageClient],
    item: Item,
    body: str,
    proposal: RefinementProposal,
    source: Path,
    *,
    unchanged: bool,
    repo: str,
    alert: CodeScanningAlert | None = None,
) -> tuple[JudgeVerdict, tuple[str, ...]]:
    """The verdict on `proposal` for `item`, and the lines of the open findings that refuse it.

    `body` is the body that refine read. An item that the review approved before, and whose body is
    `unchanged` since, keeps its approval with no model call: the review looks again only after the
    body changes. `client_of` makes the client of the verification task, only when a call is made.
    `alert` is the code scanning alert that `item` names, when it names one (#5258).
    Each review that calls the model logs one result line for `repo` with its verdict and the count
    of its open findings (#4845).
    """
    if unchanged and item.job_record.get(RefineRecordKey.JUDGE) == JudgeVerdict.APPROVED.value:
        return JudgeVerdict.APPROVED, ()
    outside_body = extract_section_and_outside(body)[0]
    if alert is not None and alert.rule_description and alert.rule_description not in outside_body:
        alert_summary = (
            f"\n\n### Code-scanning alert {alert.number}\n\n"
            f"- Rule: {alert.rule_id}\n"
            f"- Description: {alert.rule_description}\n"
            f"- Severity: {alert.severity}\n"
            f"- Path: {alert.path}\n"
        )
        judge_body = f"{outside_body}{alert_summary}"
    else:
        judge_body = outside_body

    given = VerificationInput.of(
        number=item.number,
        title=item.title,
        body=judge_body,
        plan=proposal.model_dump(mode="json"),
        source=source,
    )
    with attempt_context():
        findings = open_findings(verify(client_of(), given), given, types=JUDGE_OPEN_TYPES)
        verdict = JudgeVerdict.REFUSED if findings else JudgeVerdict.APPROVED
        prior = item.job_record.get(RefineRecordKey.TRIES) or ""
        round_num = (int(prior) if prior.isdecimal() else 0) + 1
        reviewed_body = json.dumps(
            {"body": judge_body, "plan": proposal.model_dump(mode="json")},
            sort_keys=True,
        )
        log_judge_result(
            repo,
            item.number,
            verdict,
            round_num=round_num,
            findings=len(findings),
            proposal_body=reviewed_body,
        )
    return verdict, tuple(finding_line(f).removeprefix("- ") for f in findings)
