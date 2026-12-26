"""Three-phase execution (`prepare`, `agent`, `publish`) for `devops roadmap resolve` (#7280).

Follows the ADR 0061 / #5506 credential-isolation pattern:
- `prepare` (App key + Valkey password) selects eligible items per repository, reads comments
  and checkouts, writes `work/input.json` (shared `emptyDir`) and `state/state.json` (private to
  `prepare` and `publish`).
- `agent` (model key only; no App key, no GitHub token, no Valkey password, no `state/` mount)
  enforces `require_agent_no_github_credentials()`, runs `Answerer` offline over `work/input.json`,
  and writes typed `AnswerReply` outputs and write proposals to `out/result.json` + `out/summary.json`.
- `publish` (App key + Valkey password; `run` and `state` mounted read-only) reads `state/state.json`
  and `out/result.json` with `read_run_file`, validates the typed answer model, enforces the
  gold-set gate in mode `on`, and applies only declared write kinds on unit items within per-kind caps.
  The plan that it prints takes the title and the questions of an item from the private state, and
  the results from the entries of the agent output that name one of these questions (#11402).
"""

from __future__ import annotations

import logging
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any, Final

from pydantic import Field, ValidationError

from devops_cli.config.constants import (
    CONST_GITHUB_CLONE_URL,
    CONST_ROADMAP_PHASE_INPUT_FILE,
    CONST_ROADMAP_PHASE_JSON_MAX_BYTES,
    CONST_ROADMAP_PHASE_STATE_FILE,
    CONST_ROADMAP_PHASE_SUMMARY_FILE,
)
from devops_cli.config.defaults import RowMode
from devops_cli.config.settings import Settings, load_settings
from devops_cli.exceptions.roadmap import PhaseOutputError, RoadmapImplementError
from devops_cli.git.operations import clone_repo
from devops_cli.github.request_scope import request_scope
from devops_cli.roadmap.phases.files import (
    AgentSummary,
    OutputModel,
    RunFolders,
    read_run_file,
    write_json,
)
from devops_cli.roadmap.phases.guard import require_agent_no_github_credentials
from devops_cli.roadmap.refine.refine import git_result, inspect_checkout
from devops_cli.roadmap.resolve import (
    ClassifiedQuestion,
    QuestionClass,
    ResolvedItemPlan,
    ResolveResult,
    _answers_records,
    _detect_causes,
    classify_question,
    extract_questions,
    repo_share,
    resolve_input_hash,
    rotated_targets,
    select_resolve_candidates,
)
from devops_cli.roadmap.resolve_answer import (
    READ_ONLY_TOOLS,
    AgentAnswerer,
    AnswerClass,
    AnswerEntry,
    Answerer,
    AnswerReply,
    AnswerResult,
    ItemAnswers,
    SourceKind,
    SpendCap,
    SpendCapReachedError,
    VerifiedSource,
    answer_item,
    last_answers_hash,
    render_answers_comment,
)
from devops_cli.roadmap.resolve_measure import live_run_problem, measure_useful
from devops_cli.roadmap.resolve_question_class import question_class_of
from devops_cli.roadmap.stores.store import (
    CommentJob,
    CommentKind,
    CommentTarget,
    Item,
    JobComment,
    ResolveRecordKey,
    RoadmapStore,
)

logger = logging.getLogger(__name__)

RESOLVE_RESULT_FILE: Final[str] = "result.json"


class ResolveWriteKind(StrEnum):
    """Declared GitHub write kinds that `resolve` is allowed to apply."""

    SET_MARKS = "set_marks"
    JOB_COMMENT = "job_comment"


# Per-(repo, item_number) caps for each declared resolve write kind.
RESOLVE_WRITE_CAPS: Final[dict[ResolveWriteKind, int]] = {
    ResolveWriteKind.JOB_COMMENT: 1,
    ResolveWriteKind.SET_MARKS: 2,
}


class ResolveCommentInput(OutputModel):
    """Serialized issue comment handed from `prepare` to `agent`."""

    id: int = 0
    author: str = ""
    body: str = ""
    created_at: str = ""
    url: str = ""


class ResolveQuestionInput(OutputModel):
    """Serialized classified question handed from `prepare` to `agent`."""

    text: str
    source: str
    question_class: QuestionClass
    owner_class: str | None = None


class ResolveItemInput(OutputModel):
    """Selected item and its comments prepared for offline resolution."""

    number: int
    title: str
    body: str = ""
    labels: tuple[str, ...] = ()
    job_record: dict[str, str] = Field(default_factory=dict)
    input_hash: str
    last_answers_hash: str = ""
    comments: tuple[ResolveCommentInput, ...] = ()
    causes: tuple[str, ...] = ()
    questions: tuple[ResolveQuestionInput, ...] = ()


class ResolveRepoInput(OutputModel):
    """Prepared items and pinned checkout metadata for one repository."""

    repo: str
    sha: str
    checkout_dir: str
    items: tuple[ResolveItemInput, ...] = ()


class ResolvePrepareInput(OutputModel):
    """Shared `work/input.json` written by `prepare` and read by `agent`."""

    now_iso: str
    max_questions: int
    max_tool_calls: int
    max_tokens: int
    run_cap_usd: float
    repos: tuple[ResolveRepoInput, ...] = ()


class ResolveItemState(OutputModel):
    """The title, the causes and the questions of one allowed item, as `prepare` read them."""

    number: int
    title: str
    causes: tuple[str, ...] = ()
    questions: tuple[ResolveQuestionInput, ...] = ()


class ResolveRepoState(OutputModel):
    """Private unit state per repository written by `prepare` and trusted by `publish`."""

    repo: str
    allowed_items: tuple[int, ...] = ()
    items: tuple[ResolveItemState, ...] = ()
    input_hashes: dict[int, str] = Field(default_factory=dict)
    last_answers_hashes: dict[int, str] = Field(default_factory=dict)


class ResolvePrepareState(OutputModel):
    """Private `state/state.json` written by `prepare` and read only by `publish`."""

    now_iso: str
    repos: tuple[ResolveRepoState, ...] = ()


class ResolveWriteProposal(OutputModel):
    """One proposed GitHub write produced by `agent` and checked by `publish`."""

    repo: str
    item_number: int
    kind: str
    marks: dict[str, str | None] = Field(default_factory=dict)
    comment_body: str = ""
    answers_hash: str = ""


class ResolveSourceInput(OutputModel):
    """One verified source of an answer: what it names, and the digest of its text."""

    kind: SourceKind
    ref: str
    digest: str


class ResolveAnswerEntryInput(OutputModel):
    """What the answer step did with one question, handed from `agent` to `publish`."""

    index: int = Field(ge=0)
    text: str
    result: AnswerResult
    answer_class: AnswerClass | None = None
    answer: str | None = None
    recommendation: str | None = None
    sources: tuple[ResolveSourceInput, ...] = ()


class ResolveItemResult(OutputModel):
    """Typed output for one resolved item, embedding `AnswerReply` from `resolve_answer`."""

    repo: str
    number: int
    title: str
    stopped: bool = False
    answer_reply: AnswerReply | None = None
    answers: tuple[ResolveAnswerEntryInput, ...] = ()
    answers_hash: str = ""
    writes: tuple[ResolveWriteProposal, ...] = ()


class ResolveAgentResult(OutputModel):
    """`out/result.json` written by `agent` and validated by `publish`."""

    stopped: str | None = None
    items: tuple[ResolveItemResult, ...] = ()
    writes: tuple[ResolveWriteProposal, ...] = ()


@dataclass(frozen=True)
class ResolvePublishReport:
    """Summary returned by `publish_resolve`."""

    mode: RowMode
    applied_writes: int
    refused_writes: int
    results_by_repo: dict[str, ResolveResult]


class OfflineSources:
    """`SourceReader` backed solely by the prepared checkout at `sha` and serialized comments. It
    reads each file one time, because `sha` pins its text."""

    def __init__(self, source: Path, sha: str, comments: Sequence[ResolveCommentInput]) -> None:
        from devops_cli.roadmap.refine.refine_investigation import InvestigationTools

        self._source = source
        self._sha = sha
        self._comments = tuple(comments)
        self._files: dict[str, str | None] = {}
        self._tools = InvestigationTools(source=source, sha=sha)

    def file(self, path: str) -> str | None:
        if path not in self._files:
            code, content = git_result(self._source, "show", f"{self._sha}:{path}")
            self._files[path] = content if code == 0 else None
        return self._files[path]

    def comment(self, url: str) -> str | None:
        for entry in self._comments:
            if entry.url == url:
                return entry.body
        return None

    def command(self, tool: str, arguments: Mapping[str, str | int]) -> str | None:
        import inspect

        from devops_cli.roadmap.agent_run import ToolOutcome

        if tool not in READ_ONLY_TOOLS:
            return None
        method = getattr(self._tools, tool)
        try:
            bound = inspect.signature(method).bind(**arguments)
        except TypeError:
            return None
        answered = method(*bound.args, **bound.kwargs)
        meta = answered.metadata
        outcome = meta.get("outcome") if isinstance(meta, Mapping) else meta
        if outcome in (ToolOutcome.EMPTY, ToolOutcome.ERROR):
            return None
        return str(answered.return_value)


class _RecordingAnswerer:
    """Wrap an `Answerer` to capture the raw typed `AnswerReply` produced for each item."""

    def __init__(self, inner: Answerer) -> None:
        self._inner = inner
        self.last_reply: AnswerReply | None = None

    def answer(self, item: Item, questions: Sequence[ClassifiedQuestion]) -> AnswerReply | None:
        reply = self._inner.answer(item, questions)
        self.last_reply = reply
        return reply

    def refutes(self, answer: str, quotes: Sequence[str]) -> bool:
        return self._inner.refutes(answer, quotes)


def resolve_effective_mode(*, plan_only: bool, settings: Settings | None = None) -> RowMode:
    """Return effective resolve mode: `--plan` forces `plan`; otherwise `roadmap.resolve.mode`."""
    if plan_only:
        return "plan"
    active = settings or load_settings()
    return active.roadmap.resolve.mode


def _slug(repo: str) -> str:
    return repo.replace("/", "__")


def _prepare_checkout(repo: str, source: Path | None, work_dir: Path) -> tuple[Path, str]:
    if source is not None:
        checkout = source
    else:
        checkout = work_dir / "repos" / _slug(repo)
        checkout.parent.mkdir(parents=True, exist_ok=True)
        if not (checkout / ".git").exists():
            clone_repo(CONST_GITHUB_CLONE_URL.format(repo=repo), checkout)
    sha = inspect_checkout(checkout, repo)
    return checkout, sha


def _question_input(question: ClassifiedQuestion) -> ResolveQuestionInput:
    return ResolveQuestionInput(
        text=question.text,
        source=question.source,
        question_class=question.question_class,
        owner_class=question.owner_class,
    )


def _question_of(entry: ResolveQuestionInput) -> ClassifiedQuestion:
    return ClassifiedQuestion(
        text=entry.text,
        source=entry.source,
        question_class=entry.question_class,
        owner_class=entry.owner_class,
    )


def _prepare_repo(
    target: str,
    *,
    store: RoadmapStore,
    work: Path,
    source: Path | None,
    item: int | None,
    share: int,
    now: datetime,
) -> tuple[ResolveRepoInput | None, ResolveRepoState, int]:
    """The input of `target` for the agent, which is None when the run takes no item of it, its
    private state, and how many items of it the run takes."""
    candidates = select_resolve_candidates(store, item_number=item, limit=share, now=now)
    prepared_items: list[ResolveItemInput] = []
    item_states: list[ResolveItemState] = []
    allowed_numbers: list[int] = []
    input_hashes: dict[int, str] = {}
    last_hashes: dict[int, str] = {}
    repo_input: ResolveRepoInput | None = None

    if candidates:
        checkout, sha = _prepare_checkout(target, source, work)
        for candidate in candidates:
            comments = store.comments_on(candidate.number)
            digest = resolve_input_hash(candidate, comments)
            if candidate.job_record.get(ResolveRecordKey.INPUT_HASH) == digest:
                continue
            causes = _detect_causes(candidate, comments)
            extracted = extract_questions(candidate, comments)
            classified = tuple(classify_question(q.text, source=q.source) for q in extracted)
            prev_hash = last_answers_hash(comments) or ""
            allowed_numbers.append(candidate.number)
            input_hashes[candidate.number] = digest
            last_hashes[candidate.number] = prev_hash
            questions = tuple(_question_input(q) for q in classified)
            item_states.append(
                ResolveItemState(
                    number=candidate.number,
                    title=candidate.title,
                    causes=tuple(causes),
                    questions=questions,
                )
            )
            prepared_items.append(
                ResolveItemInput(
                    number=candidate.number,
                    title=candidate.title,
                    body=candidate.body,
                    labels=tuple(candidate.labels),
                    job_record={k: v for k, v in candidate.job_record.items() if v is not None},
                    input_hash=digest,
                    last_answers_hash=prev_hash,
                    comments=tuple(
                        ResolveCommentInput(
                            id=c.id,
                            author=getattr(c, "author_login", ""),
                            body=c.body,
                            created_at=c.created_at.isoformat() if c.created_at else "",
                            url=c.url,
                        )
                        for c in comments
                    ),
                    causes=tuple(causes),
                    questions=questions,
                )
            )
        repo_input = ResolveRepoInput(
            repo=target,
            sha=sha,
            checkout_dir=str(checkout),
            items=tuple(prepared_items),
        )
    repo_state = ResolveRepoState(
        repo=target,
        allowed_items=tuple(allowed_numbers),
        items=tuple(item_states),
        input_hashes=input_hashes,
        last_answers_hashes=last_hashes,
    )
    return repo_input, repo_state, len(candidates)


def prepare_resolve(
    targets: Sequence[str],
    *,
    work_dir: Path,
    store_factory: Callable[[str], RoadmapStore],
    source: Path | None = None,
    item: int | None = None,
    limit: int | None = None,
    now: datetime | None = None,
    settings: Settings | None = None,
) -> ResolvePrepareInput:
    """Run the `prepare` phase: select items, read comments + checkouts, write input and state."""
    active_settings = settings or load_settings()
    limits = active_settings.roadmap.resolve
    effective_limit = limits.limit if limit is None else limit
    current_now = now or datetime.now(UTC)

    folders = RunFolders(work_dir).make()
    ordered_targets = rotated_targets(targets, current_now)
    remaining = effective_limit

    repo_inputs: list[ResolveRepoInput] = []
    repo_states: list[ResolveRepoState] = []

    for index, target in enumerate(ordered_targets):
        with request_scope(repo=target, row="resolve"):
            repo_input, repo_state, taken = _prepare_repo(
                target,
                store=store_factory(target),
                work=folders.work,
                source=source,
                item=item,
                share=repo_share(remaining, len(ordered_targets) - index),
                now=current_now,
            )
        remaining -= taken
        if repo_input is not None:
            repo_inputs.append(repo_input)
        repo_states.append(repo_state)

    prepare_input = ResolvePrepareInput(
        now_iso=current_now.isoformat(),
        max_questions=limits.max_questions,
        max_tool_calls=limits.max_tool_calls,
        max_tokens=limits.max_tokens,
        run_cap_usd=limits.run_cap_usd,
        repos=tuple(repo_inputs),
    )
    prepare_state = ResolvePrepareState(
        now_iso=current_now.isoformat(),
        repos=tuple(repo_states),
    )
    write_json(folders.work / CONST_ROADMAP_PHASE_INPUT_FILE, prepare_input)
    write_json(folders.state / CONST_ROADMAP_PHASE_STATE_FILE, prepare_state)
    return prepare_input


def _item_from_input(entry: ResolveItemInput, repo: str) -> Item:
    return Item(
        number=entry.number,
        title=entry.title,
        url=f"https://github.com/{repo}/issues/{entry.number}",
        body=entry.body,
        labels=frozenset(entry.labels),
        job_record=dict(entry.job_record),
    )


def _build_item_writes(
    repo: str,
    entry: ResolveItemInput,
    item: Item,
    answers: Any,
    now_iso: str,
) -> list[ResolveWriteProposal]:
    writes: list[ResolveWriteProposal] = []
    if answers.stopped:
        writes.append(
            ResolveWriteProposal(
                repo=repo,
                item_number=entry.number,
                kind=ResolveWriteKind.SET_MARKS,
                marks={ResolveRecordKey.FAILED_REASON: "answer_run_stopped"},
            )
        )
        return writes

    answers_json, owner_json = _answers_records(answers)
    if (
        entry.job_record.get(ResolveRecordKey.ANSWERS) != answers_json
        or entry.job_record.get(ResolveRecordKey.OWNER_ASKED) != owner_json
    ):
        writes.append(
            ResolveWriteProposal(
                repo=repo,
                item_number=entry.number,
                kind=ResolveWriteKind.SET_MARKS,
                marks={
                    ResolveRecordKey.ANSWERS: answers_json,
                    ResolveRecordKey.OWNER_ASKED: owner_json,
                },
            )
        )

    answers_hash = answers.answers_hash
    if entry.last_answers_hash != answers_hash:
        writes.append(
            ResolveWriteProposal(
                repo=repo,
                item_number=entry.number,
                kind=ResolveWriteKind.JOB_COMMENT,
                comment_body=render_answers_comment(item, answers),
                answers_hash=answers_hash,
            )
        )

    final_marks: dict[str, str | None] = {
        ResolveRecordKey.INPUT_HASH: entry.input_hash,
        ResolveRecordKey.COMMENTED_AT: now_iso,
        ResolveRecordKey.FAILED_REASON: None,
    }
    if entry.job_record.get(ResolveRecordKey.ANSWERS_HASH) != answers_hash:
        final_marks[ResolveRecordKey.ANSWERS_HASH] = answers_hash
        final_marks[ResolveRecordKey.ANSWERED_AT] = now_iso if answers.answered else None
        final_marks[ResolveRecordKey.USEFUL] = None
    writes.append(
        ResolveWriteProposal(
            repo=repo,
            item_number=entry.number,
            kind=ResolveWriteKind.SET_MARKS,
            marks=final_marks,
        )
    )
    return writes


def _entry_inputs(answers: ItemAnswers) -> tuple[ResolveAnswerEntryInput, ...]:
    return tuple(
        ResolveAnswerEntryInput(
            index=index,
            text=entry.question.text,
            result=entry.result,
            answer_class=entry.answer_class,
            answer=entry.answer,
            recommendation=entry.recommendation,
            sources=tuple(
                ResolveSourceInput(kind=s.kind, ref=s.ref, digest=s.digest) for s in entry.sources
            ),
        )
        for index, entry in enumerate(answers.entries)
    )


def _answer_entry(
    entry: ResolveAnswerEntryInput, questions: Sequence[ClassifiedQuestion]
) -> AnswerEntry | None:
    """`entry` on the question of the private state that it names, or None when it names none."""
    if entry.index >= len(questions) or questions[entry.index].text != entry.text:
        return None
    return AnswerEntry(
        question=questions[entry.index],
        result=entry.result,
        answer_class=entry.answer_class,
        answer=entry.answer,
        recommendation=entry.recommendation,
        sources=tuple(
            VerifiedSource(kind=s.kind, ref=s.ref, digest=s.digest) for s in entry.sources
        ),
    )


def _item_plan(state: ResolveItemState, result: ResolveItemResult) -> ResolvedItemPlan:
    """The plan of one item: the title and the questions of the private state, with the results of
    the agent output."""
    questions = tuple(_question_of(q) for q in state.questions)
    entries = (_answer_entry(entry, questions) for entry in result.answers)
    return ResolvedItemPlan(
        number=state.number,
        title=state.title,
        causes=state.causes,
        questions=questions,
        answers=ItemAnswers(
            entries=tuple(entry for entry in entries if entry is not None),
            stopped=result.stopped,
        ),
    )


def agent_resolve(
    *,
    work_dir: Path,
    answerer_factory: Callable[[Path, str, SpendCap], Answerer] | None = None,
    settings: Settings | None = None,
) -> ResolveAgentResult:
    """Run the `agent` phase: refuse GitHub credentials, resolve offline, write typed answers."""
    require_agent_no_github_credentials(error_cls=RoadmapImplementError)
    active_settings = settings or load_settings()
    folders = RunFolders(work_dir)
    raw_input = read_run_file(
        folders,
        folders.work,
        CONST_ROADMAP_PHASE_INPUT_FILE,
        limit=CONST_ROADMAP_PHASE_JSON_MAX_BYTES,
    )
    try:
        prepared = ResolvePrepareInput.model_validate_json(raw_input)
    except ValidationError as exc:
        raise PhaseOutputError(f"Invalid resolve prepare input: {exc}") from exc

    cap = SpendCap(limit_usd=prepared.run_cap_usd)
    chain = question_class_of(active_settings)
    if answerer_factory is None:
        from devops_cli.ai.client.factory import get_task_model

        model = get_task_model("refine")

        def _default_answerer(checkout: Path, sha: str, spend_cap: SpendCap) -> Answerer:
            return AgentAnswerer(
                model=model,
                source=checkout,
                sha=sha,
                cap=spend_cap,
                max_tool_calls=prepared.max_tool_calls,
                max_tokens=prepared.max_tokens,
            )

        build_answerer: Callable[[Path, str, SpendCap], Answerer] = _default_answerer
    else:
        build_answerer = answerer_factory

    item_results: list[ResolveItemResult] = []
    all_writes: list[ResolveWriteProposal] = []
    stopped: str | None = None

    for repo_entry in prepared.repos:
        if not repo_entry.items:
            continue
        checkout = Path(repo_entry.checkout_dir)
        inner_answerer = build_answerer(checkout, repo_entry.sha, cap)
        for item_entry in repo_entry.items:
            item = _item_from_input(item_entry, repo_entry.repo)
            classified = tuple(_question_of(q) for q in item_entry.questions)
            reader = OfflineSources(checkout, repo_entry.sha, item_entry.comments)
            recorder = _RecordingAnswerer(inner_answerer)
            try:
                answers = answer_item(
                    item,
                    classified,
                    answerer=recorder,
                    reader=reader,
                    max_questions=prepared.max_questions,
                    question_chain=chain,
                )
            except SpendCapReachedError:
                stopped = "spend_cap"
                break
            item_writes = _build_item_writes(
                repo_entry.repo, item_entry, item, answers, prepared.now_iso
            )
            all_writes.extend(item_writes)
            item_results.append(
                ResolveItemResult(
                    repo=repo_entry.repo,
                    number=item_entry.number,
                    title=item_entry.title,
                    stopped=answers.stopped,
                    answer_reply=recorder.last_reply,
                    answers=_entry_inputs(answers),
                    answers_hash=answers.answers_hash,
                    writes=tuple(item_writes),
                )
            )
        if stopped is not None:
            break

    result = ResolveAgentResult(
        stopped=stopped,
        items=tuple(item_results),
        writes=tuple(all_writes),
    )
    out_dir = folders.make_out()
    write_json(out_dir / RESOLVE_RESULT_FILE, result)
    write_json(
        out_dir / CONST_ROADMAP_PHASE_SUMMARY_FILE,
        AgentSummary(counts={"items": len(item_results), "writes": len(all_writes)}),
    )
    return result


def _parse_write_kind(raw_kind: str) -> ResolveWriteKind | None:
    try:
        return ResolveWriteKind(raw_kind)
    except ValueError:
        return None


def _apply_one_write(store: RoadmapStore, proposal: ResolveWriteProposal) -> None:
    item = store.item(proposal.item_number)
    if item is None:
        return
    if proposal.kind == ResolveWriteKind.SET_MARKS:
        typed_marks: dict[ResolveRecordKey, str | None] = {
            ResolveRecordKey(k): v for k, v in proposal.marks.items()
        }
        store.set_marks(item, typed_marks)
        return
    if proposal.kind == ResolveWriteKind.JOB_COMMENT:
        store.job_comment(
            CommentTarget.issue(proposal.item_number),
            JobComment(
                job=CommentJob.RESOLVE,
                key=f"resolve-{proposal.item_number}",
                kind=CommentKind.EVENT,
                body=proposal.comment_body,
                facts={"answers_hash": proposal.answers_hash},
            ),
        )


def _load_publish_inputs(folders: RunFolders) -> tuple[ResolvePrepareState, ResolveAgentResult]:
    raw_state = read_run_file(
        folders,
        folders.state,
        CONST_ROADMAP_PHASE_STATE_FILE,
        limit=CONST_ROADMAP_PHASE_JSON_MAX_BYTES,
    )
    try:
        state = ResolvePrepareState.model_validate_json(raw_state)
    except ValidationError as exc:
        logger.exception("Resolve publish validation error in state file")
        raise PhaseOutputError(f"Invalid resolve state file: {exc}") from exc

    raw_result = read_run_file(
        folders,
        folders.out,
        RESOLVE_RESULT_FILE,
        limit=CONST_ROADMAP_PHASE_JSON_MAX_BYTES,
    )
    try:
        agent_result = ResolveAgentResult.model_validate_json(raw_result)
    except ValidationError as exc:
        logger.exception("Resolve publish validation error in answer file")
        raise PhaseOutputError(f"Invalid resolve answer file: {exc}") from exc
    return state, agent_result


def _apply_capped_proposals(
    proposals: Sequence[ResolveWriteProposal],
    allowed_by_repo: Mapping[str, set[int]],
    *,
    effective_mode: RowMode,
    stores: dict[str, RoadmapStore],
    store_factory: Callable[[str], RoadmapStore],
) -> tuple[int, int]:
    used_counts: Counter[tuple[str, int, ResolveWriteKind]] = Counter()
    applied = 0
    refused = 0
    for proposal in proposals:
        if proposal.item_number not in allowed_by_repo.get(proposal.repo, set()):
            logger.warning(
                "Refused resolve write outside unit: repo=%s item=%s kind=%s",
                proposal.repo,
                proposal.item_number,
                proposal.kind,
            )
            refused += 1
            continue
        parsed_kind = _parse_write_kind(proposal.kind)
        if parsed_kind is None:
            logger.warning(
                "Refused resolve write with undeclared kind: repo=%s item=%s kind=%s",
                proposal.repo,
                proposal.item_number,
                proposal.kind,
            )
            refused += 1
            continue
        cap_key = (proposal.repo, proposal.item_number, parsed_kind)
        cap_limit = RESOLVE_WRITE_CAPS[parsed_kind]
        if used_counts[cap_key] >= cap_limit:
            logger.warning(
                "Refused resolve write over cap: repo=%s item=%s kind=%s cap=%d",
                proposal.repo,
                proposal.item_number,
                parsed_kind.value,
                cap_limit,
            )
            refused += 1
            continue
        used_counts[cap_key] += 1
        if effective_mode == "on":
            with request_scope(repo=proposal.repo, row="resolve"):
                store = stores.setdefault(proposal.repo, store_factory(proposal.repo))
                _apply_one_write(store, proposal)
            applied += 1
    return applied, refused


def publish_resolve(
    *,
    work_dir: Path,
    store_factory: Callable[[str], RoadmapStore],
    mode: RowMode | None = None,
    plan_only: bool = False,
    now: datetime | None = None,
    settings: Settings | None = None,
) -> ResolvePublishReport:
    """Run the `publish` phase: validate typed output and apply only allowed, capped writes."""
    active_settings = settings or load_settings()
    effective_mode: RowMode = (
        "plan" if plan_only else (mode or active_settings.roadmap.resolve.mode)
    )
    state, agent_result = _load_publish_inputs(RunFolders(work_dir))

    if effective_mode == "off":
        return ResolvePublishReport(
            mode="off", applied_writes=0, refused_writes=0, results_by_repo={}
        )

    if effective_mode == "on":
        problem = live_run_problem()
        if problem is not None:
            raise PhaseOutputError(problem)

    allowed_by_repo = {r.repo: set(r.allowed_items) for r in state.repos}
    stores: dict[str, RoadmapStore] = {}
    current_now = now or datetime.now(UTC)

    proposals = list(agent_result.writes) or [
        w for item_out in agent_result.items for w in item_out.writes
    ]
    applied, refused = _apply_capped_proposals(
        proposals,
        allowed_by_repo,
        effective_mode=effective_mode,
        stores=stores,
        store_factory=store_factory,
    )

    results_by_repo: dict[str, ResolveResult] = {}
    for repo_state in state.repos:
        states = {item_state.number: item_state for item_state in repo_state.items}
        repo_items = tuple(
            _item_plan(states[it.number], it)
            for it in agent_result.items
            if it.repo == repo_state.repo and it.number in states
        )
        with request_scope(repo=repo_state.repo, row="resolve"):
            store = stores.setdefault(repo_state.repo, store_factory(repo_state.repo))
            share = measure_useful(store, now=current_now, write=effective_mode == "on")
        results_by_repo[repo_state.repo] = ResolveResult(
            processed=len(repo_items) if effective_mode == "on" else 0,
            skipped=0,
            items=repo_items,
            stopped=agent_result.stopped,
            useful_share=share,
        )

    return ResolvePublishReport(
        mode=effective_mode,
        applied_writes=applied,
        refused_writes=refused,
        results_by_repo=results_by_repo,
    )


__all__ = [
    "RESOLVE_RESULT_FILE",
    "RESOLVE_WRITE_CAPS",
    "OfflineSources",
    "ResolveAgentResult",
    "ResolveAnswerEntryInput",
    "ResolveCommentInput",
    "ResolveItemInput",
    "ResolveItemResult",
    "ResolveItemState",
    "ResolvePrepareInput",
    "ResolvePrepareState",
    "ResolvePublishReport",
    "ResolveQuestionInput",
    "ResolveRepoInput",
    "ResolveRepoState",
    "ResolveSourceInput",
    "ResolveWriteKind",
    "ResolveWriteProposal",
    "agent_resolve",
    "prepare_resolve",
    "publish_resolve",
    "resolve_effective_mode",
]
