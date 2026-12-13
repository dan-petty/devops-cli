"""The answer step of `devops roadmap resolve` (#4808): an answer only with a verified source.

The rule chain of `resolve` gives each open question a class. This step answers the questions of
class `ANSWERABLE`, writes each `P_STEP` question as a criterion that names a person, and gives each
`OWNER` question the owner frame of #3077. `FORM` and `WAIT` keep their rule.

- **Answer.** One pydantic-ai agent run for each item (`AgentAnswerer`) with the read-only tools of
  refine's investigation at the pinned commit. Its reply (`AnswerReply`) gives a class and the
  sources of each answer, and a recommendation for each owner question.
- **Source gate.** `verify_source` keeps a source only when it holds its quote: a `path:line` of
  the pinned commit, the page of a comment of the repository, or a read-only tool that runs again.
  An answer with no verified source is dropped, and the item gets the owner frame.
- **Post-check.** `post_check` refuses a text that gives an agent a step that AGENTS.md keeps for a
  person, such as a merge or a secret value. A sentence that names a person as the actor passes.
- **Refute.** One challenger call tests each best-practice answer and each frame recommendation.
- **Spend.** `SpendCap` sums the spend of each recorded model call (`observe_llm_calls`) and stops
  the run before a call that would take it above the cap.

The comment of an item holds the hash of its answers, so a round posts a comment only when the
answers change (`last_answers_hash`).
"""

from __future__ import annotations

import inspect
import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final, Protocol

from pydantic import ConfigDict, Field
from pydantic_ai.exceptions import UsageLimitExceeded

from devops_cli.ai.client.structured import StructuredReply, structured_output_type
from devops_cli.config.constants import CONST_ROADMAP_RESOLVE_COMMENT_MARKER
from devops_cli.config.defaults import (
    DEFAULT_ROADMAP_RESOLVE_MAX_QUESTIONS,
    DEFAULT_ROADMAP_RESOLVE_MAX_TOKENS,
    DEFAULT_ROADMAP_RESOLVE_MAX_TOOL_CALLS,
)
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.agent_run import ToolOutcome
from devops_cli.roadmap.body_hash import hash_text
from devops_cli.roadmap.owner_question import OwnerQuestion, QuestionOption
from devops_cli.roadmap.owner_steps import owner_class_of
from devops_cli.roadmap.post_merge_step import post_merge_criterion_text
from devops_cli.roadmap.refine.refine_investigation import InvestigationTools
from devops_cli.roadmap.resolve import (
    ClassifiedQuestion,
    QuestionClass,
    read_owner_decisions,
)
from devops_cli.telemetry.instruments import ROADMAP_RESOLVE_ANSWERS_TOTAL, emit

if TYPE_CHECKING:
    from pydantic_ai.capabilities import Hooks

    from devops_cli.roadmap.decision_point import DecisionRecord, ResolverChain
    from devops_cli.roadmap.resolve_question_class import QuestionClassCase
    from devops_cli.roadmap.stores.store import IssueComment, Item, RoadmapStore

# The tools of the investigation that read the pinned commit and write nothing.
READ_ONLY_TOOLS: Final[tuple[str, ...]] = ("search_code", "list_files", "read_file")
_ANSWERS_BLOCK: Final[re.Pattern[str]] = re.compile(
    r"<!-- resolve-answers:(?P<hash>[0-9a-f]{64}) -->"
)
_PATH_REF: Final[re.Pattern[str]] = re.compile(
    r"(?P<path>[^\s:]+):(?P<start>\d+)(?:-(?P<end>\d+))?"
)
_PERSON_ACTOR: Final[re.Pattern[str]] = re.compile(
    r"\b(?:a|the)\s+(?:person|owner|maintainer)\b", re.IGNORECASE
)
_SENTENCE_END: Final[re.Pattern[str]] = re.compile(r"(?<=[.!?])\s+|\n+")


class AnswerClass(StrEnum):
    """What holds an answer: one read-only command, a recorded owner decision, a document of the
    repository, or a best practice, which the challenger tests."""

    K_TOOL = "K_TOOL"
    K_REC = "K_REC"
    K_DOC = "K_DOC"
    K_BP = "K_BP"


class AnswerResult(StrEnum):
    """What the step did with one question. The value is a label of the answers counter."""

    ANSWERED = "answered"
    NO_SOURCE = "no_source"
    REFUSED = "refused"
    REFUTED = "refuted"
    FRAMED = "framed"
    CRITERION = "criterion"
    RULE = "rule"
    UNANSWERED = "unanswered"


# The results of a question that the step frames for the owner in place of an answer.
_DROPPED: Final[frozenset[AnswerResult]] = frozenset(
    {
        AnswerResult.NO_SOURCE,
        AnswerResult.REFUSED,
        AnswerResult.REFUTED,
        AnswerResult.FRAMED,
        AnswerResult.UNANSWERED,
    }
)


class SourceKind(StrEnum):
    """The kind of a cited source."""

    PATH = "path"
    COMMENT = "comment"
    COMMAND = "command"


class AnswerSource(StructuredReply):
    """One source that an answer cites, with the exact text of the source that holds the answer."""

    model_config = ConfigDict(frozen=True)

    kind: SourceKind = Field(description="path, comment or command.")
    ref: str = Field(
        min_length=1,
        description=(
            "For path: the path and the line or lines, such as `src/app.py:12` or "
            "`docs/a.md:3-5`. For comment: the page of the comment. For command: the name of a "
            "tool of the run, `search_code`, `list_files` or `read_file`."
        ),
    )
    quote: str = Field(min_length=1, description="The exact text of the source.")
    arguments: dict[str, str | int] = Field(
        default_factory=dict, description="For command: the arguments of the tool call."
    )


class ProposedAnswer(StructuredReply):
    """The answer of one question, or the recommendation of the frame of an owner question."""

    model_config = ConfigDict(frozen=True)

    question: int = Field(ge=0, description="The index of the question.")
    answer_class: AnswerClass
    answer: str = Field(min_length=1)
    sources: tuple[AnswerSource, ...] = Field(min_length=1)


class AnswerReply(StructuredReply):
    """The reply of the agent run: at most one answer for each question."""

    model_config = ConfigDict(frozen=True)

    answers: tuple[ProposedAnswer, ...] = ()


class Refutation(StructuredReply):
    """The reply of the challenger: whether the quotes fail to support the answer, and why."""

    model_config = ConfigDict(frozen=True)

    refuted: bool
    reason: str = ""


@dataclass(frozen=True)
class VerifiedSource:
    """A source that holds its quote: what it names, and the SHA-256 of the text that holds it."""

    kind: SourceKind
    ref: str
    digest: str


class SourceReader(Protocol):
    """The texts that a source can name, read at the pinned commit."""

    def file(self, path: str) -> str | None:
        """The text of `path` at the pinned commit, or None when the commit does not hold it."""

    def comment(self, url: str) -> str | None:
        """The body of the comment of the repository at `url`, or None when there is none."""

    def command(self, tool: str, arguments: Mapping[str, str | int]) -> str | None:
        """The answer of the read-only `tool` with `arguments`, or None when it found nothing."""


class Answerer(Protocol):
    """The model edge of the step: the answer run of one item, and the challenger."""

    def answer(self, item: Item, questions: Sequence[ClassifiedQuestion]) -> AnswerReply | None:
        """The reply for `questions`, or None when the run ended with no reply."""

    def refutes(self, answer: str, quotes: Sequence[str]) -> bool:
        """Whether the challenger finds that `quotes` do not support `answer`."""


def _plain(text: str) -> str:
    return " ".join(text.split()).casefold()


def _holds(text: str, quote: str) -> bool:
    wanted = _plain(quote)
    return bool(wanted) and wanted in _plain(text)


def _verified(source: AnswerSource, ref: str, text: str | None) -> VerifiedSource | None:
    if text is None or not _holds(text, source.quote):
        return None
    return VerifiedSource(kind=source.kind, ref=ref, digest=hash_text(text))


def _path_text(ref: str, reader: SourceReader) -> str | None:
    matched = _PATH_REF.fullmatch(ref.strip())
    if matched is None:
        return None
    path = matched["path"]
    if path.startswith("/") or ".." in Path(path).parts:
        return None
    content = reader.file(path)
    if content is None:
        return None
    lines = content.splitlines()
    start = int(matched["start"])
    end = int(matched["end"] or start)
    if not 1 <= start <= end <= len(lines):
        return None
    return "\n".join(lines[start - 1 : end])


def verify_source(source: AnswerSource, reader: SourceReader) -> VerifiedSource | None:
    """The verified form of `source`, or None when its source does not hold its quote: a path
    outside the repository, a line that the pinned commit does not hold, a comment that is not on
    the repository, or a tool that is not read-only."""
    if source.kind is SourceKind.PATH:
        return _verified(source, source.ref.strip(), _path_text(source.ref, reader))
    if source.kind is SourceKind.COMMENT:
        return _verified(source, source.ref.strip(), reader.comment(source.ref.strip()))
    if source.ref not in READ_ONLY_TOOLS:
        return None
    named = " ".join(f"{key}={value}" for key, value in sorted(source.arguments.items()))
    ref = f"{source.ref} {named}".strip()
    return _verified(source, ref, reader.command(source.ref, source.arguments))


def post_check(text: str) -> str | None:
    """The owner-only class of the first sentence of `text` that gives an agent a step that
    AGENTS.md keeps for a person, or None when the text passes. A sentence that names a person
    as the actor passes, so a criterion of a person step passes."""
    for sentence in _SENTENCE_END.split(text):
        kind = owner_class_of(sentence)
        if kind is not None and not _PERSON_ACTOR.search(sentence):
            return kind
    return None


@dataclass(frozen=True)
class AnswerEntry:
    """What the step did with one question: its result, the answer and the sources it keeps, and
    for an owner question the recommendation of its frame, which is no answer."""

    question: ClassifiedQuestion
    result: AnswerResult
    answer_class: AnswerClass | None = None
    answer: str | None = None
    sources: tuple[VerifiedSource, ...] = ()
    recommendation: str | None = None

    @property
    def label_class(self) -> str:
        """The answer class of a kept answer, else the rule class of the question."""
        return (self.answer_class or self.question.question_class).value

    def record(self) -> dict[str, Any]:
        """The entry as the job record holds it (ADR 0049): the question hash, the class, the
        result, the answer hash and the sources."""
        return {
            "source": self.question.source,
            "class": self.question.question_class.value,
            "text": self.question.text,
            "wake_at": self.question.wake_at,
            "owner_class": self.question.owner_class,
            "question_hash": hash_text(self.question.text),
            "result": self.result.value,
            "answer_class": self.answer_class.value if self.answer_class else None,
            "answer_hash": hash_text(self.answer) if self.answer else None,
            "recommendation_hash": hash_text(self.recommendation) if self.recommendation else None,
            "sources": [
                {"kind": s.kind.value, "ref": s.ref, "digest": s.digest} for s in self.sources
            ],
        }


@dataclass(frozen=True)
class ItemAnswers:
    """The answers of one item, the owner frame it asks, and whether the answer run stopped."""

    entries: tuple[AnswerEntry, ...] = ()
    frame: OwnerQuestion | None = None
    stopped: bool = False
    question_decisions: tuple[DecisionRecord, ...] = ()

    @property
    def answered(self) -> bool:
        """Whether the step kept at least one answer: only such an item counts in the useful
        share."""
        return any(entry.result is AnswerResult.ANSWERED for entry in self.entries)

    @property
    def answers_hash(self) -> str:
        """The hash of every entry and of the frame: a new hash is a new comment."""
        payload = {
            "entries": [entry.record() for entry in self.entries],
            "frame": self.frame.hash if self.frame else None,
        }
        return hash_text(json.dumps(payload, sort_keys=True, ensure_ascii=True))


def _kept(
    proposal: ProposedAnswer | None,
    reader: SourceReader,
    answerer: Answerer,
    *,
    challenge: bool,
) -> tuple[AnswerResult, tuple[VerifiedSource, ...]]:
    """The result of `proposal` after the gate, the post-check and the challenger."""
    if proposal is None:
        return AnswerResult.UNANSWERED, ()
    held = [(s.quote, found) for s in proposal.sources if (found := verify_source(s, reader))]
    if not held:
        return AnswerResult.NO_SOURCE, ()
    if post_check(proposal.answer) is not None:
        return AnswerResult.REFUSED, ()
    if challenge and answerer.refutes(proposal.answer, [quote for quote, _ in held]):
        return AnswerResult.REFUTED, ()
    return AnswerResult.ANSWERED, tuple(found for _, found in held)


def _criterion(text: str) -> str:
    return post_merge_criterion_text(text)


def _frame(item: Item, entry: AnswerEntry) -> OwnerQuestion:
    """The owner frame of `entry`: the recommendation that passed the gate, the post-check and
    the challenger, else the rule of AGENTS.md, and the item and the sources as evidence."""
    texts = MESSAGES.roadmap
    evidence = [texts.resolve_owner_question_evidence.format(url=item.url)]
    evidence.extend(f"`{source.ref}`" for source in entry.sources)
    return OwnerQuestion(
        marker=CONST_ROADMAP_RESOLVE_COMMENT_MARKER,
        question=entry.question.text,
        options=tuple(
            QuestionOption(text=text, result=result)
            for text, result in texts.resolve_owner_question_options.items()
        ),
        recommendation=entry.recommendation or texts.resolve_owner_question_recommendation,
        evidence=tuple(evidence),
    )


def _entry(
    question: ClassifiedQuestion,
    proposal: ProposedAnswer | None,
    reader: SourceReader,
    answerer: Answerer,
) -> AnswerEntry:
    if question.question_class in {QuestionClass.FORM, QuestionClass.WAIT}:
        return AnswerEntry(question=question, result=AnswerResult.RULE)
    if question.question_class is QuestionClass.P_STEP:
        return AnswerEntry(
            question=question, result=AnswerResult.CRITERION, answer=_criterion(question.text)
        )
    owner = question.question_class is QuestionClass.OWNER
    challenge = owner or (proposal is not None and proposal.answer_class is AnswerClass.K_BP)
    result, sources = _kept(proposal, reader, answerer, challenge=challenge)
    if owner:
        # The step answers no owner question: a kept answer is the recommendation of its frame.
        kept = result is AnswerResult.ANSWERED and proposal is not None
        return AnswerEntry(
            question=question,
            result=AnswerResult.FRAMED,
            sources=sources,
            recommendation=proposal.answer if kept and proposal is not None else None,
        )
    if result is not AnswerResult.ANSWERED or proposal is None:
        return AnswerEntry(question=question, result=result)
    return AnswerEntry(
        question=question,
        result=AnswerResult.ANSWERED,
        answer_class=proposal.answer_class,
        answer=proposal.answer,
        sources=sources,
    )


def answer_item(
    item: Item,
    classified: Sequence[ClassifiedQuestion],
    *,
    answerer: Answerer,
    reader: SourceReader,
    max_questions: int = DEFAULT_ROADMAP_RESOLVE_MAX_QUESTIONS,
    question_chain: ResolverChain[QuestionClassCase] | None = None,
) -> ItemAnswers:
    """The answers of the first `max_questions` questions of `item` (`roadmap.resolve.max_questions`).
    The model runs only for an `ANSWERABLE` or an `OWNER` question. When `question_chain` is set,
    `resolve.question_class` evaluates each `ANSWERABLE` question and records its decision while
    keeping the answer unchanged in `shadow` mode. The first question that gets no answer gets
    the owner frame; a later one waits for a later round, as in refine (#3077)."""
    from devops_cli.roadmap.resolve_question_class import QuestionClassCase

    questions = tuple(classified[:max_questions])
    decisions: list[DecisionRecord] = []
    if question_chain is not None:
        for index, question in enumerate(questions):
            if question.question_class is QuestionClass.ANSWERABLE:
                decisions.append(
                    question_chain.decide(
                        QuestionClassCase(
                            text=question.text,
                            source=question.source,
                            classified_class=question.question_class.value,
                            owner_class=question.owner_class,
                        ),
                        subject=f"{item.number}:{index}",
                    )
                )
    proposals: dict[int, ProposedAnswer] = {}
    if any(q.question_class in {QuestionClass.ANSWERABLE, QuestionClass.OWNER} for q in questions):
        reply = answerer.answer(item, questions)
        if reply is None:
            return ItemAnswers(stopped=True, question_decisions=tuple(decisions))
        for proposal in reply.answers:
            if proposal.question < len(questions):
                proposals.setdefault(proposal.question, proposal)
    entries = tuple(
        _entry(question, proposals.get(index), reader, answerer)
        for index, question in enumerate(questions)
    )
    dropped = next((e for e in entries if e.result in _DROPPED), None)
    frame = _frame(item, dropped) if dropped is not None else None
    return ItemAnswers(
        entries=entries,
        frame=frame,
        question_decisions=tuple(decisions),
    )


def _entry_line(entry: AnswerEntry) -> str:
    question = entry.question
    extra = ""
    if question.wake_at:
        extra = f" (wake_at={question.wake_at})"
    elif question.owner_class:
        extra = f" (owner_class={question.owner_class})"
    line = (
        f"- [{entry.label_class}] {entry.result.value} ({question.source}){extra}: {question.text}"
    )
    if entry.result is AnswerResult.ANSWERED and entry.answer:
        cited = ", ".join(f"`{source.ref}`" for source in entry.sources)
        line += f"\n  - Answer: {entry.answer} Sources: {cited}"
    elif entry.result is AnswerResult.CRITERION and entry.answer:
        line += f"\n  - Criterion: {entry.answer}"
    return line


def render_answers_comment(item: Item, answers: ItemAnswers) -> str:
    """The comment of `item`: the frame when it asks one, the summary of each question, and the
    hidden block with the answers hash. The frame starts with the marker of the job."""
    head = answers.frame.render() if answers.frame else CONST_ROADMAP_RESOLVE_COMMENT_MARKER
    lines = [
        head,
        "",
        MESSAGES.roadmap.resolve_summary_heading.format(number=item.number),
        "",
        *(_entry_line(entry) for entry in answers.entries),
        "",
        f"<!-- resolve-answers:{answers.answers_hash} -->",
    ]
    return "\n".join(lines)


def last_answers_hash(comments: Sequence[IssueComment]) -> str | None:
    """The answers hash of the newest comment of the job on the item, or None."""
    for comment in reversed(comments):
        if CONST_ROADMAP_RESOLVE_COMMENT_MARKER not in comment.body:
            continue
        found = _ANSWERS_BLOCK.findall(comment.body)
        if found:
            return str(found[-1])
    return None


def emit_answer_counts(answers: ItemAnswers) -> None:
    """Add one count of `devops_cli_roadmap_resolve_answers_total` for each question."""
    for entry in answers.entries:
        emit(
            ROADMAP_RESOLVE_ANSWERS_TOTAL,
            1,
            {"class": entry.label_class, "result": entry.result.value},
        )


class SpendCapReachedError(UsageLimitExceeded):
    """The next model call of the run would take its spend above the cap. It is a limit of the
    usage, so an investigation that it stops ends as one that spent its budget."""

    def __init__(self, *, spent_usd: float, limit_usd: float) -> None:
        self.spent_usd = spent_usd
        self.limit_usd = limit_usd
        super().__init__(
            MESSAGES.roadmap.resolve_spend_cap.format(spent=spent_usd, limit=limit_usd)
        )


@dataclass
class SpendCap:
    """The spend of one run and its cap, `roadmap.resolve.run_cap_usd`. `observe` reads each
    recorded model call; the estimate of the next call is the cost of the largest call of the run."""

    limit_usd: float
    spent_usd: float = 0.0
    largest_call_usd: float = 0.0
    stopped: bool = False

    def observe(self, call: Mapping[str, Any]) -> None:
        """Count one recorded model call. A call that the response cache answered costs nothing."""
        if call.get("cached"):
            return
        cost = float(call.get("cost_usd") or 0.0)
        self.spent_usd += cost
        self.largest_call_usd = max(self.largest_call_usd, cost)

    def allows(self, next_call_usd: float | None = None) -> bool:
        """Whether a call of `next_call_usd`, by default the largest call so far, keeps the run
        at or below the cap."""
        estimate = self.largest_call_usd if next_call_usd is None else next_call_usd
        return self.spent_usd < self.limit_usd and (
            round(self.spent_usd + estimate, 9) <= self.limit_usd
        )

    def check(self) -> None:
        """Raise `SpendCapReachedError` before a call that the cap does not allow."""
        if not self.allows():
            self.stopped = True
            raise SpendCapReachedError(spent_usd=self.spent_usd, limit_usd=self.limit_usd)

    def hooks(self) -> Hooks[Any]:
        """The pydantic-ai hook that checks the cap before each model request of a run."""
        from pydantic_ai.capabilities import Hooks

        async def _before(ctx: Any, request_context: Any) -> Any:
            self.check()
            return request_context

        return Hooks(before_model_request=_before)


@dataclass
class AgentAnswerer:
    """The answer run and the challenger, on the model of the task `refine`, whose investigation
    tools the run uses at commit `sha` of the checkout at `source`, with no web tool. The answer
    run of one item stops at `max_tool_calls` requests or tool calls, or at `max_tokens` tokens
    (`roadmap.resolve`)."""

    model: Any
    source: Path
    sha: str
    cap: SpendCap
    max_tool_calls: int = DEFAULT_ROADMAP_RESOLVE_MAX_TOOL_CALLS
    max_tokens: int = DEFAULT_ROADMAP_RESOLVE_MAX_TOKENS
    tools: InvestigationTools = field(init=False)

    def __post_init__(self) -> None:
        self.tools = InvestigationTools(source=self.source, sha=self.sha)

    def answer(self, item: Item, questions: Sequence[ClassifiedQuestion]) -> AnswerReply | None:
        """The reply of one agent run for `questions`, or None when the run stopped. It raises
        `SpendCapReachedError` when the cap stops the run."""
        from pydantic_ai.usage import UsageLimits

        from devops_cli.ai.spend.ledger import observe_llm_calls
        from devops_cli.ai.task_loader import load_task_prompt
        from devops_cli.roadmap.refine.refine_investigation import (
            InvestigationStopped,
            investigate,
            task_window,
        )

        self.cap.check()
        request = {
            "number": item.number,
            "title": item.title,
            "body": item.body,
            "questions": [
                {
                    "index": index,
                    "class": question.question_class.value,
                    "owner_class": question.owner_class,
                    "text": question.text,
                }
                for index, question in enumerate(questions)
            ],
            "owner_decisions": [
                {"source": d.source, "date": d.date, "quote": d.quote}
                for d in read_owner_decisions()
            ],
        }
        with observe_llm_calls(self.cap.observe):
            reply = investigate(
                self.model,
                load_task_prompt("roadmap_resolve_answer.md"),
                json.dumps(request, ensure_ascii=False, indent=1),
                self.tools,
                AnswerReply,
                limits=UsageLimits(
                    request_limit=self.max_tool_calls,
                    tool_calls_limit=self.max_tool_calls,
                    total_tokens_limit=self.max_tokens,
                ),
                window=task_window("refine"),
                record_metrics=False,
                capabilities=(self.cap.hooks(),),
                name="resolve_answer",
            )
        if self.cap.stopped:
            raise SpendCapReachedError(spent_usd=self.cap.spent_usd, limit_usd=self.cap.limit_usd)
        return None if isinstance(reply, InvestigationStopped) else reply

    def refutes(self, answer: str, quotes: Sequence[str]) -> bool:
        """Whether one challenger call finds that `quotes` do not support `answer`."""
        from devops_cli.ai.client.factory import build_agent
        from devops_cli.ai.spend.ledger import observe_llm_calls
        from devops_cli.ai.task_loader import load_task_prompt

        self.cap.check()
        agent = build_agent(
            self.model,
            output_type=structured_output_type(Refutation),
            instructions=load_task_prompt("roadmap_resolve_refute.md"),
            capabilities=[self.cap.hooks()],
            stage="analysis",
            name="resolve_refute",
        )
        document = json.dumps({"answer": answer, "quotes": list(quotes)}, ensure_ascii=False)
        with observe_llm_calls(self.cap.observe):
            result = agent.run_sync(document)
        return bool(result.output.refuted)


@dataclass
class CheckoutSources:
    """The sources of the checkout at `source` at commit `sha`, and the comments of `repo`."""

    source: Path
    sha: str
    store: RoadmapStore
    repo: str
    tools: InvestigationTools = field(init=False)

    def __post_init__(self) -> None:
        self.tools = InvestigationTools(source=self.source, sha=self.sha)

    def file(self, path: str) -> str | None:
        """The text of `path` at the pinned commit, or None when the commit does not hold it."""
        from devops_cli.roadmap.refine.refine import git_result

        code, content = git_result(self.source, "show", f"{self.sha}:{path}")
        return content if code == 0 else None

    def comment(self, url: str) -> str | None:
        """The body of the comment of `repo` at `url`, or None when no comment has that page."""
        pattern = rf"https://github\.com/{re.escape(self.repo)}/issues/(\d+)#issuecomment-(\d+)"
        matched = re.fullmatch(pattern, url, flags=re.IGNORECASE)
        if matched is None:
            return None
        comment_id = int(matched[2])
        for comment in self.store.comments_on(int(matched[1])):
            if comment.url == url or comment.id == comment_id:
                return comment.body
        return None

    def command(self, tool: str, arguments: Mapping[str, str | int]) -> str | None:
        """The answer of the read-only `tool` with `arguments`, or None when the tool is not
        read-only, the arguments do not fit it, or it found nothing."""
        if tool not in READ_ONLY_TOOLS:
            return None
        method = getattr(self.tools, tool)
        try:
            bound = inspect.signature(method).bind(**arguments)
        except TypeError:
            return None
        answered = method(*bound.args, **bound.kwargs)
        meta = answered.metadata
        # A cut answer holds its outcome in a dict with the cap (`cut_answer`).
        outcome = meta.get("outcome") if isinstance(meta, Mapping) else meta
        if outcome in (ToolOutcome.EMPTY, ToolOutcome.ERROR):
            return None
        return str(answered.return_value)


__all__ = [
    "READ_ONLY_TOOLS",
    "AgentAnswerer",
    "AnswerClass",
    "AnswerEntry",
    "AnswerReply",
    "AnswerResult",
    "AnswerSource",
    "Answerer",
    "CheckoutSources",
    "ItemAnswers",
    "ProposedAnswer",
    "Refutation",
    "SourceKind",
    "SourceReader",
    "SpendCap",
    "SpendCapReachedError",
    "VerifiedSource",
    "answer_item",
    "emit_answer_counts",
    "last_answers_hash",
    "post_check",
    "render_answers_comment",
    "verify_source",
]
