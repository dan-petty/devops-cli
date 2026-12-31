"""The runs with read tools of a review: the search and the premise run of a plan, the reviewer of
defects of a delivery, and the confirm run.

A diff shows a part of the code only, so a reviewer that reads the diff alone cannot check what it
says about the rest. The runs of this module read the clone at the head of the pull request with
`search_code`, `list_files` and `read_file` and can write nothing:

- The search (`roadmap_review_search.md`), for a plan, looks for texts that stay in the repository
  and say the opposite after the change, and for callers that break and that the plan does not name.
  Its blocking claims that do not hold go into the review for defects. The agent phase of the stage
  Job makes this search and the confirm run on a plan before its pull request opens (#12055).
- The premise run (`roadmap_review_premise.md`), for a plan in the stage Job only, follows the input
  of the issue from a real run to the failure that the issue describes. When no real run reaches
  the failure, the confirm run gets that as one more claim (#12087).
- The reviewer of defects of a delivery (`roadmap_review_delivery.md`) reads the code that the diff
  does not show, and reports each defect. It makes two runs, and neither sees the other, because
  two runs find more of the defects than one (#12052, #12053).
- The confirm run (`roadmap_review_confirm.md` for a plan, `roadmap_review_confirm_delivery.md` for
  a delivery) gets each statement of a review that asks for a fix. It says whether the files confirm
  the statement, and whether the defect is blocking or small.

A review keeps needs fix only for the statements that the confirm run did not take away with the
answer false or small. The run gets one more turn when its reply leaves out an id. A statement that
still has no answer stays, and an answer with an unknown id counts for nothing. The confirm run
decides only needs fix: a discard and an issue changed stand, and the review for defects then also
names the confirmed claims of the search. A run that stops, fails or goes over its budget raises, so
the review has no verdict.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from functools import partial
from itertools import zip_longest
from pathlib import Path
from textwrap import shorten
from typing import Final, Literal

from pydantic import Field
from pydantic_ai import UsageLimits

from devops_cli.ai.client.factory import get_task_model
from devops_cli.ai.client.structured import StructuredReply
from devops_cli.ai.task_loader import load_task_prompt
from devops_cli.config.constants import (
    CONST_ROADMAP_REVIEW_RUN_MAX_REQUESTS,
    CONST_ROADMAP_REVIEW_RUN_MAX_TOOL_CALLS,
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
    ReplyEvidence,
    ReplyVerdict,
    ReviewCase,
    Reviewer,
    ReviewReply,
    SettledEvidence,
    SettledReply,
)
from devops_cli.roadmap.steps.review_judge import review_request

_TASK: Final[str] = "review_defects"
_MOST_CLAIMS: Final[int] = 30
# The claim about the premise comes on top of those of the search.
_MOST_STATEMENTS: Final[int] = len(Reviewer) * EVIDENCE_LINES + _MOST_CLAIMS + 1
# The runs of the reviewer of defects of a delivery. In the trial on 23 heads with 16 known blocking
# defects, one run found 4.0 of them, two runs 5.3 and three runs 6.0.
_DEFECT_RUNS: Final[int] = 2
# The most characters of the place of a claim in a review: a path with a line, and a short name.
_PLACE_CHARS: Final[int] = 120


class Claim(StructuredReply):
    """One claim that the search or the premise run checked."""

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


class PathStep(StructuredReply):
    """One step of the way from the start of a real run to the failure."""

    place: str = Field(max_length=200, description="The file and line that you read")
    does: str = Field(
        max_length=300,
        description="What the code there does with the input, and what it leaves out",
    )


class NeededValue(StructuredReply):
    """One value that the failing code needs. The reply names the code that makes it, because a run
    that wrote the path alone did not see that no code makes the value (#12087)."""

    value: str = Field(
        max_length=200,
        description="The file, finding, record or state that the failing code gets",
    )
    made_at: str = Field(
        max_length=200,
        description="The file and line of the code that makes it in a real run, not of the code that passes it on",
    )
    gives: str = Field(
        max_length=400,
        description="What that code gives for the input of the issue, and what it leaves out",
    )
    made: bool = Field(
        description="True when that code makes this value for the input of the issue"
    )


class PremiseReply(StructuredReply):
    """The reply of the premise run. The step reads the last three fields only. The other ones make
    the run read the path before it answers."""

    entry: str = Field(
        max_length=300,
        description="The command, schedule, job step or request that starts a real run, and its input",
    )
    started_by: str = Field(
        max_length=300,
        description="The file and line that starts it with this input, or that nothing does",
    )
    path: list[PathStep] = Field(min_length=1, max_length=20)
    inputs: list[NeededValue] = Field(min_length=1, max_length=8)
    occurs: Literal["yes", "no", "not_a_failure", "unknown"]
    decides: str = Field(max_length=300, description="The file and line that decides the answer")
    reason: str = Field(
        max_length=370, description="What a real run does there, in at most two short sentences"
    )


class ClaimReview(StructuredReply):
    """The reply of the search. The step reads only the claims."""

    claims: list[Claim] = Field(min_length=6, max_length=_MOST_CLAIMS)
    verdict: ReplyVerdict
    reason: str = Field(max_length=900)


class Checked(StructuredReply):
    """The answer of the confirm run for one statement."""

    id: str = Field(max_length=12, description="The id of the statement")
    place: str = Field(max_length=300, description="The file and line that decides it")
    fact: Literal["true", "false"] = Field(
        description="True only when the text of the change and the code there confirm the statement AND its effect follows"
    )
    severity: Literal["blocking", "minor", "none"] = Field(
        description="`none` for a false statement"
    )
    why: str = Field(max_length=400)


class Checks(StructuredReply):
    """The reply of the confirm run."""

    checked: list[Checked] = Field(min_length=1, max_length=_MOST_STATEMENTS)


@dataclass(frozen=True)
class _Statement:
    """One statement for the confirm run: the review that it is of, whether it is a claim of the
    search or of the premise run, what the run gets with its id, and the evidence line that names it
    in the review."""

    id: str
    reviewer: Reviewer
    searched: bool
    place: str
    statement: str
    effect: str
    shown: SettledEvidence


def _diff_file(place: str, files: Sequence[str]) -> str:
    """The file of the diff that `place` names, else the tasks of a plan, else the first file.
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


def _claim_note(claim: Claim) -> str:
    """The evidence note of `claim`, at most `TEXT_CHARS` characters. The fix agent needs the effect,
    so when the note is too long, the place and then the claim are cut and the effect is not."""
    head = "Does not hold: "
    note = f"{head}{claim.claim} ({claim.place}) {claim.effect}"
    if len(note) <= TEXT_CHARS:
        return note
    place = shorten(claim.place, _PLACE_CHARS, placeholder=" ...")
    tail = f" ({place}) {claim.effect}"
    left = TEXT_CHARS - len(head) - len(tail)
    return f"{head}{shorten(claim.claim, left, placeholder=' ...')}{tail}"


def _statements(
    replies: Mapping[Reviewer, ReviewReply], claims: Sequence[Claim], files: Sequence[str]
) -> list[_Statement]:
    """The statements of the replies that ask for a fix, then `claims` for the review for defects.
    The run gets the reason of the reviewer with each evidence note, as the trial of the prompt
    did."""
    found: list[tuple[Reviewer, bool, str, str, str, SettledEvidence]] = []
    for reviewer, reply in replies.items():
        if not _asks_fix(reply, files):
            continue
        for each in reply.evidence:
            place = f"{each.path}:{each.line}" if each.line else each.path
            shown = SettledEvidence(path=each.path, line=each.line, note=each.note)
            if each.path not in files:
                note = f"{place}: {each.note}"[:TEXT_CHARS]
                shown = SettledEvidence(path=_diff_file(place, files), note=note)
            found.append((reviewer, False, place, reply.reason, each.note, shown))
        if not reply.evidence:
            shown = SettledEvidence(path=_diff_file("", files), note=reply.reason)
            found.append((reviewer, False, "", reply.reason, "", shown))
    for claim in claims:
        shown = SettledEvidence(path=_diff_file(claim.place, files), note=_claim_note(claim))
        statement = f"This does not hold: {claim.claim}"
        found.append((Reviewer.DEFECTS, True, claim.place, statement, claim.effect, shown))
    return [_Statement(f"s{number}", *each) for number, each in enumerate(found, start=1)]


def _missing_answers(
    statements: Sequence[_Statement], heard: list[Checked], checks: Checks
) -> str | None:
    """The message to the confirm run about the statements that its reply does not answer. The
    answers of the reply go into `heard`, because the next reply can hold only the missing ones."""
    heard += checks.checked
    answered = {each.id for each in heard}
    left = [each.id for each in statements if each.id not in answered]
    if not left:
        return None
    return (
        "Answer each statement by its id, also when two of them have the same text. "
        f"These ids have no answer: {', '.join(left)}."
    )


def _taken_away(answers: Sequence[Checked]) -> dict[str, str]:
    """Why each statement that the run did not confirm is taken away, by its id: `false` or
    `small`. An id with two answers stays confirmed when one of them confirms it."""
    confirmed = {each.id for each in answers if (each.fact, each.severity) == ("true", "blocking")}
    return {
        each.id: "false" if each.fact == "false" else "small"
        for each in answers
        if each.id not in confirmed
    }


def _settled(
    reply: ReviewReply, own: Sequence[_Statement], away: Mapping[str, str], files: Sequence[str]
) -> ReviewReply | SettledReply:
    """`reply` after the confirm run, with the statements `own` of its review."""
    if not own:
        return reply
    verdict, reason = reply.verdict, reply.reason
    stays = [each for each in own if each.id not in away]
    kept = [each.shown for each in stays]
    asks = _asks_fix(reply, files)
    if not asks and verdict is not ReplyVerdict.MERGEABLE:
        # `publish` needs one line at a file of the diff for a discard. The claims get the rest of
        # the lines, and at least half of them.
        first = sorted(reply.evidence, key=lambda each: each.path not in files)
        room = max(EVIDENCE_LINES - len(kept), EVIDENCE_LINES // 2)
        kept = [*(SettledEvidence(**each.model_dump()) for each in first[:room]), *kept]
    elif kept:
        verdict = ReplyVerdict.NEEDS_FIX
        # Only the reason of the reviewer can hold the defect, so it stays with one of its own
        # statements. The count then says that the reason can also speak of one that is gone.
        count = f"{len(kept)} of {len(own)} statement(s) of this review stay."
        if all(each.searched for each in stays):
            reason = f"{count} The search found them."
        elif len(kept) < len(own):
            reason = f"{count} {reply.reason}"[:TEXT_CHARS]
    else:
        verdict = ReplyVerdict.MERGEABLE
        reason = f"The files confirm none of the {len(own)} statement(s) as a blocking defect."
        for each in own:
            note = f"Not confirmed ({away[each.id]}): {each.shown.note}"[:TEXT_CHARS]
            kept.append(each.shown.model_copy(update={"note": note}))
    return SettledReply(verdict=verdict, reason=reason, evidence=kept[:EVIDENCE_LINES])


def _run[T: StructuredReply](
    prompt_file: str,
    request: str,
    reply: type[T],
    tools: InvestigationTools,
    pull: int,
    check: Callable[[T], str | None] | None = None,
    *,
    name: str,
) -> T:
    """The reply of one run with read tools. A run that stops with no reply raises."""
    outcome = investigate(
        get_task_model(_TASK),
        load_task_prompt(prompt_file),
        request,
        tools,
        reply,
        limits=UsageLimits(
            request_limit=CONST_ROADMAP_REVIEW_RUN_MAX_REQUESTS,
            tool_calls_limit=CONST_ROADMAP_REVIEW_RUN_MAX_TOOL_CALLS,
            total_tokens_limit=load_settings().roadmap.review.token_budget,
        ),
        output_check=check,
        output_retries=1 if check is None else 2,
        window=task_window(_TASK),
        row="review",
        toolset=TOOLSET_JUDGE,
        request_type="judge",
        stage=_TASK,
        name=name,
    )
    if isinstance(outcome, InvestigationStopped):
        message = (
            f"The run `{name}` for #{pull} stopped with no reply "
            f"({outcome.stop_reason}). Its limits are {CONST_ROADMAP_REVIEW_RUN_MAX_REQUESTS} "
            f"requests, {CONST_ROADMAP_REVIEW_RUN_MAX_TOOL_CALLS} tool calls and "
            "`roadmap.review.token_budget`."
        )
        raise stopped_error(outcome, message, task=_TASK)
    return outcome


def _read_tools(source: Path, head: str) -> InvestigationTools:
    """The read tools on commit `head` of the clone at `source`. A tool answers "no match" when git
    cannot read the commit. The confirm run would then see an empty repository and take each
    statement away, so a clone without the commit raises."""
    git(source, "cat-file", "-e", f"{head}^{{commit}}", operation="roadmap.step.review")
    return InvestigationTools(source=source, sha=head, web=False)


def _confirmed(
    case: ReviewCase,
    replies: Mapping[Reviewer, ReviewReply],
    claims: Sequence[Claim],
    tools: InvestigationTools,
    prompt_file: str,
) -> dict[Reviewer, ReviewReply | SettledReply]:
    """`replies` and the `claims` of the search and of the premise run after the confirm run with
    `prompt_file`. There is no run when no review asks for a fix and there is no claim."""
    statements = _statements(replies, claims, case.files)
    away: dict[str, str] = {}
    if statements:
        listed = [
            {"id": s.id, "place": s.place, "statement": s.statement, "effect": s.effect}
            for s in statements
        ]
        request = review_request(case, task_window(_TASK))
        heard: list[Checked] = []
        last = _run(
            prompt_file,
            f"{request}\n\nStatements:\n{json.dumps(listed, indent=1)}",
            Checks,
            tools,
            case.pull,
            partial(_missing_answers, statements, heard),
            name="review_confirm",
        )
        away = _taken_away([*heard, *last.checked])
    return {
        reviewer: _settled(
            reply, [each for each in statements if each.reviewer is reviewer], away, case.files
        )
        for reviewer, reply in replies.items()
    }


def premise_claims(case: ReviewCase, *, source: Path, head: str) -> list[Claim]:
    """The claim that the failure of the issue occurs, when the premise run finds that no real run
    reaches it. The run reads commit `head` of the clone at `source`."""
    reply = _run(
        "roadmap_review_premise.md",
        review_request(case, task_window(_TASK)),
        PremiseReply,
        _read_tools(source, head),
        case.pull,
        name="review_premise",
    )
    if reply.occurs != "no":
        return []
    return [
        Claim(
            claim="The failure of the issue occurs in a real run.",
            place=reply.decides,
            holds=False,
            effect=f"The premise is false: {reply.reason}",
            blocking=True,
        )
    ]


def settled_replies(
    case: ReviewCase,
    replies: Mapping[Reviewer, ReviewReply],
    *,
    source: Path,
    head: str,
    premise: Sequence[Claim] = (),
) -> dict[Reviewer, ReviewReply | SettledReply]:
    """The replies of the two reviewers of a plan after the search and the confirm run, which read
    commit `head` of the clone at `source`. The confirm run gets the claims `premise` before those
    of the search."""
    tools = _read_tools(source, head)
    search = _run(
        "roadmap_review_search.md",
        review_request(case, task_window(_TASK)),
        ClaimReview,
        tools,
        case.pull,
        name="review_search",
    )
    claims = [*premise, *(each for each in search.claims if each.blocking and not each.holds)]
    return _confirmed(case, replies, claims, tools, "roadmap_review_confirm.md")


def _no_place(reason: str) -> ReplyEvidence:
    """The reason of a run that names no place, as a line of evidence that says so."""
    return ReplyEvidence(path="no place", note=shorten(reason, 300, placeholder=" ..."))


def _joined(replies: Sequence[ReviewReply], files: Sequence[str]) -> ReviewReply:
    """One reply of the runs of one reviewer: the strongest verdict, and the reasons and the evidence
    of the runs that do not answer mergeable. The evidence takes turns between the runs, so the
    limit of the lines cuts the last ones of each. A run with no evidence gives its reason as one
    line, so the confirm run also answers for it beside the places of another run. A discard that `publish` reads as needs fix is
    one here, so it does not discard on the evidence of another run."""
    asking = [each for each in replies if each.verdict is not ReplyVerdict.MERGEABLE]
    if not asking:
        return replies[0]
    verdicts = [
        ReplyVerdict.NEEDS_FIX if _asks_fix(each, files) else each.verdict for each in asking
    ]
    room = TEXT_CHARS // len(asking) - 1
    turns = zip_longest(*(each.evidence or [_no_place(each.reason)] for each in asking))
    return ReviewReply(
        verdict=max(verdicts, key=list(ReplyVerdict).index),
        reason=" ".join(shorten(each.reason, room, placeholder=" ...") for each in asking),
        evidence=[each for turn in turns for each in turn if each is not None][:EVIDENCE_LINES],
    )


def delivery_replies(
    case: ReviewCase, issue: ReviewReply, *, source: Path, head: str
) -> dict[Reviewer, ReviewReply | SettledReply]:
    """The replies of the two reviewers of a delivery after the confirm run: `issue`, and the reply
    of the reviewer of defects, whose runs read commit `head` of the clone at `source`."""
    tools = _read_tools(source, head)
    request = review_request(case, task_window(_TASK))
    defects = [
        _run(
            "roadmap_review_delivery.md",
            request,
            ReviewReply,
            tools,
            case.pull,
            name="review_defects",
        )
        for _ in range(_DEFECT_RUNS)
    ]
    replies = {Reviewer.ISSUE: issue, Reviewer.DEFECTS: _joined(defects, case.files)}
    return _confirmed(case, replies, (), tools, "roadmap_review_confirm_delivery.md")


__all__ = ["delivery_replies", "premise_claims", "settled_replies"]
