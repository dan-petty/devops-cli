"""The match judge of `devops roadmap eval resolve`: whether an answer says the same as its gold
answer (#11650).

`judge_match` asks `LLMJudge` of `pydantic-evals`, with the rubric of `roadmap_resolve_match.md`,
if the answer gives the same decision or fact as the gold answer. It permits more detail.

`PLANTED_PAIRS` holds one pair with a known verdict for a match, for more detail and for each kind
of difference. A run asks the judge for these pairs first (`wrong_planted_pairs`), so a judge that
gives one verdict for all texts scores no gold case.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, Any, Final, NamedTuple, cast

from devops_cli.ai.client.models import AIClientError
from devops_cli.lang import MESSAGES

if TYPE_CHECKING:
    from pydantic_evals.evaluators import EvaluationReason

    from devops_cli.roadmap.resolve_answer import SpendCap


class PairKind(StrEnum):
    """How the answer of a planted pair differs from its gold answer."""

    SAME = "same"
    MORE_DETAIL = "more detail"
    OPPOSITE = "opposite"
    OTHER_SUBJECT = "other subject"


@dataclass(frozen=True)
class PlantedPair:
    """An answer and a gold answer to one question, with a known verdict."""

    kind: PairKind
    question: str
    answer: str
    gold: str

    @property
    def matches(self) -> bool:
        """Whether the answer says the same as the gold answer."""
        return self.kind in {PairKind.SAME, PairKind.MORE_DETAIL}


class MatchVerdict(NamedTuple):
    """Whether an answer says the same as its gold answer, and why."""

    matched: bool
    reason: str


# The match judge: the verdict on a question, an answer and its gold answer.
type Matches = Callable[[str, str, str], MatchVerdict]

# The questions and the gold answers are of the gold set. The first two answers are answers of the
# second live run of 2026-12-25. The refutation prompt refused the one of ADR 0043, and both texts
# of that pair leave out one equal sentence, the names of the superseded records. The answer on the
# authors holds two details that its gold answer leaves out, and it ends after the second one.
PLANTED_PAIRS: Final[tuple[PlantedPair, ...]] = (
    PlantedPair(
        kind=PairKind.SAME,
        question="Which record is the merge-gate record?",
        answer=(
            "The merge-gate record is ADR 0043, "
            "docs/adr/0043-required-checks-and-main-ruleset-gate-merges.md. It holds the live "
            "merge-gate rules."
        ),
        gold=(
            "ADR 0043, `docs/adr/0043-required-checks-and-main-ruleset-gate-merges.md`. It holds "
            "the required checks."
        ),
    ),
    PlantedPair(
        kind=PairKind.MORE_DETAIL,
        question="Which authors does the alternatives selection keep?",
        answer=(
            "The selection keeps trusted authors: people with write access (OWNER, MEMBER, "
            "COLLABORATOR) and the trusted bots, the Service App bot and `github-actions[bot]`. "
            "It leaves out items of another bot or an outside account. Currently it also needs "
            "refine approval for a bot item."
        ),
        gold=(
            "`is_trusted` keeps a person with write access, the Service App bot and "
            "`github-actions[bot]`. The selection leaves out an item of another bot or of an "
            "account without write access."
        ),
    ),
    PlantedPair(
        kind=PairKind.OPPOSITE,
        question="Should the guard keep an implicit `git` allowance?",
        answer=(
            "Yes. Keep it. A test that must start real git then needs no "
            "`@pytest.mark.live('git')`."
        ),
        gold=("No. Remove it. A test that must start real git uses `@pytest.mark.live('git')`."),
    ),
    PlantedPair(
        kind=PairKind.OTHER_SUBJECT,
        question="Does the 6Gi memory limit change in the same pull request?",
        answer=(
            "The pull request sets `MALLOC_ARENA_MAX=2` in the `env` of the container, so all "
            "lanes use the free chunks of the same arenas."
        ),
        gold=(
            "No. The limit stays 6Gi. The project lowers it only after a quiet period with no OOM "
            "kill, and not in the same change as the fix."
        ),
    ),
)


def judge_match(
    model: Any, cap: SpendCap, *, question: str, answer: str, gold: str
) -> MatchVerdict:
    """The verdict of `LLMJudge` on `answer`: whether it says the same as `gold`.

    `LLMJudge` takes the model object of the project, so its call goes to the gateway. The library
    owns the agent of the call, and that agent writes no spend record. `Agent.override` gives it
    the capabilities of the agents of the project and the check of `cap` before each request."""
    from pydantic_ai.exceptions import ModelAPIError, UnexpectedModelBehavior
    from pydantic_evals.evaluators import EvaluatorContext, LLMJudge
    from pydantic_evals.evaluators.llm_as_a_judge import _judge_input_output_expected_agent
    from pydantic_evals.otel.span_tree import SpanTree

    from devops_cli.ai.client.factory import request_capabilities
    from devops_cli.ai.spend.ledger import observe_llm_calls
    from devops_cli.ai.task_loader import load_task_prompt
    from devops_cli.roadmap.agent_run import model_call_error

    cap.check()
    judge = LLMJudge(
        rubric=load_task_prompt("roadmap_resolve_match.md"),
        model=model,
        include_input=True,
        include_expected_output=True,
        assertion={"evaluation_name": "match", "include_reason": True},
    )
    pair = EvaluatorContext(
        name=None,
        inputs=question,
        output=answer,
        expected_output=gold,
        metadata=None,
        duration=0.0,
        _span_tree=SpanTree(),
        attributes={},
        metrics={},
    )
    carried = request_capabilities(model, request_type="judge", stage="analysis")
    with (
        _judge_input_output_expected_agent.override(
            name="resolve_match", capabilities=[*carried, cap.hooks()]
        ),
        observe_llm_calls(cap.observe),
    ):
        try:
            graded = cast("dict[str, EvaluationReason]", judge.evaluate_sync(pair))["match"]
        except ModelAPIError as exc:
            raise model_call_error(exc, "The match judge's") from exc
        except UnexpectedModelBehavior as exc:
            raise AIClientError(MESSAGES.roadmap.resolve_gold_no_verdict) from exc
    return MatchVerdict(matched=graded.value is True, reason=graded.reason or "")


def wrong_planted_pairs(matches: Matches) -> tuple[str, ...]:
    """The kind of each planted pair that `matches` gets wrong, with the reason of its verdict."""
    verdicts = [(pair, matches(pair.question, pair.answer, pair.gold)) for pair in PLANTED_PAIRS]
    return tuple(
        f"{pair.kind.value} ({verdict.reason})"
        for pair, verdict in verdicts
        if verdict.matched is not pair.matches
    )


__all__ = [
    "PLANTED_PAIRS",
    "MatchVerdict",
    "Matches",
    "PairKind",
    "PlantedPair",
    "judge_match",
    "wrong_planted_pairs",
]
