"""The search and the confirm run of the review of a plan.

The diff of a plan holds no code, so the two reviewers (`review_judge`) cannot check what they say
about the code. For a plan, the `agent` phase makes two more runs, which read the clone at the head
of the pull request with `search_code`, `list_files` and `read_file` and can write nothing:

- The search (`roadmap_review_search.md`) looks for texts that stay in the repository and say the
  opposite after the change. Its blocking claims that do not hold go into the review for defects.
- The confirm run (`roadmap_review_confirm.md`) gets each statement of a review that asks for a fix.
  It says whether the files confirm the statement, and whether the defect is blocking or small.

A review keeps needs fix only for the statements that the confirm run did not take away with the
answer false or small. A statement with no answer stays, and an answer with an unknown id counts for
nothing. The confirm run decides only needs fix: a discard and an issue changed stand, and the
review for defects then also names the confirmed claims of the search. A run that stops, fails or
goes over its budget raises, so the review has no verdict.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Literal

from pydantic import Field
from pydantic_ai import UsageLimits

from devops_cli.ai.client.factory import get_task_model
from devops_cli.ai.client.structured import StructuredReply
from devops_cli.ai.task_loader import load_task_prompt
from devops_cli.config.constants import (
    CONST_ROADMAP_REVIEW_PLAN_MAX_REQUESTS,
    CONST_ROADMAP_REVIEW_PLAN_MAX_TOOL_CALLS,
)
from devops_cli.config.settings import load_settings
from devops_cli.roadmap.clone_git import git
from devops_cli.roadmap.refine.refine_investigation import (
    InvestigationStopped,
    InvestigationTools,
    investigate,
    task_window,
)
from devops_cli.roadmap.refine.refine_judge import TOOLSET_JUDGE, stopped_error
from devops_cli.roadmap.steps.review_facts import (
    EVIDENCE_LINES,
    TEXT_CHARS,
    ReplyVerdict,
    ReviewCase,
    Reviewer,
    ReviewReply,
    SettledEvidence,
    SettledReply,
)
from devops_cli.roadmap.steps.review_judge import review_request

_TASK: Final[str] = "review_defects"


class Claim(StructuredReply):
    """One claim that the search checked."""

    claim: str = Field(
        max_length=300,
        description="What the plan states or silently needs from the system that exists, in one sentence",
    )
    place: str = Field(
        max_length=300, description="The file and line of the repository that you read for it"
    )
    holds: bool = Field(description="True when the code there agrees with the plan")
    effect: str = Field(
        max_length=400,
        description="When it does not hold: the wrong result after an agent builds the plan as written. Else an empty text",
    )
    blocking: bool = Field(
        description="True when the built plan would not do what the issue asks, would break something that works, or could not be built or proven"
    )


class ClaimReview(StructuredReply):
    """The reply of the search. The step reads only the claims."""

    claims: list[Claim] = Field(min_length=6, max_length=30)
    verdict: ReplyVerdict
    reason: str = Field(max_length=900)


class Checked(StructuredReply):
    """The answer of the confirm run for one statement."""

    id: str = Field(max_length=12, description="The id of the statement")
    place: str = Field(max_length=300, description="The file and line that decides it")
    fact: Literal["true", "false"] = Field(
        description="True only when the text of the plan and the code there confirm the statement AND its effect follows"
    )
    severity: Literal["blocking", "minor", "none"] = Field(
        description="`none` for a false statement"
    )
    why: str = Field(max_length=400)


class Checks(StructuredReply):
    """The reply of the confirm run."""

    checked: list[Checked] = Field(min_length=1, max_length=30)


@dataclass(frozen=True)
class _Statement:
    """One statement for the confirm run: the review that it is of, what the run gets with its id,
    and the evidence line that names it in the review."""

    id: str
    reviewer: Reviewer
    place: str
    statement: str
    effect: str
    shown: SettledEvidence


def _plan_file(place: str, files: Sequence[str]) -> str:
    """The file of the diff that `place` names, else the tasks of the plan, which an agent builds.
    `publish` keeps only evidence at a file of the diff."""
    return min(
        files, key=lambda path: (path not in place, not path.endswith("/tasks.md")), default=""
    )


def _asks_fix(reply: ReviewReply, files: Sequence[str]) -> bool:
    """Whether `publish` reads `reply` as needs fix, as `review.model_judgement` does: a discard
    with no evidence in the diff is one too."""
    if reply.verdict is ReplyVerdict.DISCARD:
        return not any(each.path in files for each in reply.evidence)
    return reply.verdict is ReplyVerdict.NEEDS_FIX


def _statements(
    replies: Mapping[Reviewer, ReviewReply], claims: Sequence[Claim], files: Sequence[str]
) -> list[_Statement]:
    """The statements of the replies that ask for a fix, then `claims` for the review for defects.
    The run gets the reason of the reviewer with each evidence note, as the trial of the prompt
    did."""
    found: list[tuple[Reviewer, str, str, str, SettledEvidence]] = []
    for reviewer, reply in replies.items():
        if not _asks_fix(reply, files):
            continue
        for each in reply.evidence:
            place = f"{each.path}:{each.line}" if each.line else each.path
            shown = SettledEvidence(path=each.path, line=each.line, note=each.note)
            if each.path not in files:
                note = f"{place}: {each.note}"[:TEXT_CHARS]
                shown = SettledEvidence(path=_plan_file(place, files), note=note)
            found.append((reviewer, place, reply.reason, each.note, shown))
        if not reply.evidence:
            shown = SettledEvidence(path=_plan_file("", files), note=reply.reason)
            found.append((reviewer, "", reply.reason, "", shown))
    for claim in claims:
        note = f"Does not hold: {claim.claim} ({claim.place}) {claim.effect}"[:TEXT_CHARS]
        shown = SettledEvidence(path=_plan_file(claim.place, files), note=note)
        found.append((Reviewer.DEFECTS, claim.place, claim.claim, claim.effect, shown))
    return [_Statement(f"s{number}", *each) for number, each in enumerate(found, start=1)]


def _taken_away(checks: Checks) -> dict[str, str]:
    """Why each statement that the run did not confirm is taken away, by its id: `false` or
    `small`. An id with two answers stays confirmed when one of them confirms it."""
    confirmed = {
        each.id for each in checks.checked if (each.fact, each.severity) == ("true", "blocking")
    }
    return {
        each.id: "false" if each.fact == "false" else "small"
        for each in checks.checked
        if each.id not in confirmed
    }


def _settled(
    reply: ReviewReply, own: Sequence[_Statement], away: Mapping[str, str], files: Sequence[str]
) -> ReviewReply | SettledReply:
    """`reply` after the confirm run, with the statements `own` of its review."""
    if not own:
        return reply
    verdict, reason = reply.verdict, reply.reason
    kept = [each.shown for each in own if each.id not in away]
    asks = _asks_fix(reply, files)
    if not asks and verdict is not ReplyVerdict.MERGEABLE:
        kept = [*(SettledEvidence(**each.model_dump()) for each in reply.evidence), *kept]
    elif kept:
        verdict = ReplyVerdict.NEEDS_FIX
        # The reason of the reviewer speaks of all its statements, so it stays only when all stay.
        if not asks or len(kept) < len(own):
            reason = f"{len(kept)} of {len(own)} statement(s) of this review are blocking defects."
    else:
        verdict = ReplyVerdict.MERGEABLE
        reason = f"The files confirm none of the {len(own)} statement(s) as a blocking defect."
        for each in own:
            note = f"Not confirmed ({away[each.id]}): {each.shown.note}"[:TEXT_CHARS]
            kept.append(each.shown.model_copy(update={"note": note}))
    return SettledReply(verdict=verdict, reason=reason, evidence=kept[:EVIDENCE_LINES])


def _run[T: StructuredReply](
    name: str, prompt_file: str, request: str, reply: type[T], tools: InvestigationTools, pull: int
) -> T:
    """The reply of one run with read tools. A run that stops with no reply raises."""
    outcome = investigate(
        get_task_model(_TASK),
        load_task_prompt(prompt_file),
        request,
        tools,
        reply,
        limits=UsageLimits(
            request_limit=CONST_ROADMAP_REVIEW_PLAN_MAX_REQUESTS,
            tool_calls_limit=CONST_ROADMAP_REVIEW_PLAN_MAX_TOOL_CALLS,
            total_tokens_limit=load_settings().roadmap.review.token_budget,
        ),
        output_retries=1,
        window=task_window(_TASK),
        row="review",
        toolset=TOOLSET_JUDGE,
        request_type="judge",
        stage=_TASK,
        name=name,
    )
    if isinstance(outcome, InvestigationStopped):
        message = (
            f"The run `{name}` of pull request #{pull} stopped with no reply "
            f"({outcome.stop_reason}). Its limits are {CONST_ROADMAP_REVIEW_PLAN_MAX_REQUESTS} "
            f"requests, {CONST_ROADMAP_REVIEW_PLAN_MAX_TOOL_CALLS} tool calls and "
            "`roadmap.review.token_budget`."
        )
        raise stopped_error(outcome, message, task=_TASK)
    return outcome


def settled_replies(
    case: ReviewCase, replies: Mapping[Reviewer, ReviewReply], *, source: Path, head: str
) -> dict[Reviewer, ReviewReply | SettledReply]:
    """The replies of the two reviewers of a plan after the search and the confirm run, which read
    commit `head` of the clone at `source`."""
    # A tool answers "no match" when git cannot read the commit. The confirm run would then see an
    # empty repository and take each statement away.
    git(source, "cat-file", "-e", f"{head}^{{commit}}", operation="roadmap.step.review")
    tools = InvestigationTools(source=source, sha=head, web=False)
    request = review_request(case, task_window(_TASK))
    search = _run(
        "review_search", "roadmap_review_search.md", request, ClaimReview, tools, case.pull
    )
    claims = [each for each in search.claims if each.blocking and not each.holds]
    statements = _statements(replies, claims, case.files)
    away: dict[str, str] = {}
    if statements:
        listed = [
            {"id": s.id, "place": s.place, "statement": s.statement, "effect": s.effect}
            for s in statements
        ]
        request = f"{request}\n\nStatements:\n{json.dumps(listed, indent=1)}"
        checks = _run(
            "review_confirm", "roadmap_review_confirm.md", request, Checks, tools, case.pull
        )
        away = _taken_away(checks)
    return {
        reviewer: _settled(
            reply, [each for each in statements if each.reviewer is reviewer], away, case.files
        )
        for reviewer, reply in replies.items()
    }


__all__ = ["settled_replies"]
