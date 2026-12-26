"""The refine unit on the phases `prepare`, `agent`, `read`, `judge` and `publish` (#10265).

Each phase runs in its own container of `roadmap-refine` and runs stages of the engine
(`refine.refine_one_item` runs the same stages in one process). The phases exchange files under
`--work`:

- `prepare` (App key) makes the clone, selects the item with the rules of a round and runs
  `read_round`. It writes `state/state.json`, and `work/input.json` when a model must run.
- `agent` (model key only) runs `draft_round` on `work/input.json` and writes `out/draft.json`.
- `read` (App key) runs `decide_round` on the draft: the checks of code, the blockers, the
  check-out, the named pull requests and the reads of intake for each deferred part. It writes
  `state/decision.json`, and `work/review.json` when the review must run.
- `judge` (model key only) runs `review_round` and the intake calls of the deferred parts, and
  writes `verdict/review.json`.
- `publish` (App key) runs `finish_round` and writes the result as a round does (`RefineWriter`),
  through `UnitWrites`.

The model phases mount no `state/`, and a phase with the App key reads their outputs as data
(`read_run_file`): the item, the repository and each input come from `state/`, and an output that
names another item is refused. A model call that failed is an output too, so `publish` records it as
a round does, and the unit then fails (ADR 0061).
"""

from __future__ import annotations

import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Any, Self

from pydantic import Field, ValidationError, model_validator

from devops_cli.ai.client import get_llm_client
from devops_cli.ai.client.factory import get_task_model
from devops_cli.ai.client.models import AIClientError, AICredentialsError
from devops_cli.config.constants import (
    CONST_ROADMAP_PHASE_INPUT_FILE,
    CONST_ROADMAP_PHASE_JSON_MAX_BYTES,
    CONST_ROADMAP_PHASE_STATE_FILE,
    CONST_ROADMAP_REFINE_DECISION_FILE,
    CONST_ROADMAP_REFINE_DRAFT_FILE,
    CONST_ROADMAP_REFINE_REVIEW_FILE,
    CONST_ROADMAP_REFINE_STATE_MAX_BYTES,
    CONST_ROADMAP_REFINE_VERDICT_DIR,
)
from devops_cli.exceptions.git import GitHubNotAnIssueError
from devops_cli.exceptions.roadmap import PhaseOutputError, RoadmapRefineError
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.agent_run import ensure_agent_run_context
from devops_cli.roadmap.checkout import CheckoutJob, run_attempt
from devops_cli.roadmap.failure import FailureClass, StepName
from devops_cli.roadmap.git_blob import BlobReader
from devops_cli.roadmap.intake.intake import IntakePlan
from devops_cli.roadmap.intake.intake_model import IntakeModel, build_intake_model
from devops_cli.roadmap.intake.intake_replay import (
    IntakeAnswers,
    IntakeSnapshot,
    ask_model,
    replayed_plan,
)
from devops_cli.roadmap.job_result import AttemptContext, attempt_context
from devops_cli.roadmap.phases.files import OutputModel, RunFolders, read_run_file, write_json
from devops_cli.roadmap.phases.guard import require_agent_no_github_credentials
from devops_cli.roadmap.refine import refine as engine
from devops_cli.roadmap.refine.refine import (
    DeferralPart,
    RefinedItem,
    RefineFailure,
    RefinePlan,
    RefineWriter,
    RoundDecision,
    RoundDraft,
    RoundInput,
    RoundReview,
    WaitingItem,
)
from devops_cli.roadmap.refine.unit_writes import UnitWrites
from devops_cli.roadmap.stores.store import ItemTree, JudgeVerdict

if TYPE_CHECKING:
    from devops_cli.roadmap.stage.stage import StageClient
    from devops_cli.roadmap.stores.store import Item, RoadmapStore


class ModelFailure(OutputModel):
    """The model call that ended a model phase, without the item: `RefineFailure` with the names of
    its classes. `credentials` is set when the provider refused the key, which says nothing about
    the item (#8184)."""

    error: str = Field(pattern=r"^[A-Za-z_]{1,64}$")
    failure_class: FailureClass
    violations: int = 0
    item_caused: bool = False
    placeholder: bool = False
    step: StepName = StepName.INVESTIGATE
    credentials: bool = False

    @classmethod
    def of(cls, item: Item, repo: str, exc: AIClientError) -> Self:
        """The failure `exc` of the model call for `item`, logged as a round logs it."""
        credentials = isinstance(exc, AICredentialsError)
        failure = (
            RefineFailure.of(item, exc) if credentials else engine.failed_item(item, repo, exc)
        )
        return cls(
            error=failure.error,
            failure_class=failure.failure_class,
            violations=failure.violations,
            item_caused=failure.item_caused,
            placeholder=failure.placeholder,
            step=failure.step,
            credentials=credentials,
        )

    def for_item(self, item: Item) -> RefineFailure:
        """This failure as the round records it for `item`."""
        return RefineFailure(item=item, **self.model_dump(exclude={"credentials"}))


class PreparedState(OutputModel):
    """`state/state.json`: what `prepare` read, and the item that the unit works on. `early` is the
    result of a round that asks no model, and `round_` the input of one that does."""

    item: int
    repo: str
    source: Path
    sha: str
    waiting: list[WaitingItem] = Field(default_factory=list)
    early: RefinedItem | None = None
    round_: RoundInput | None = None
    tally: AttemptContext


class DraftInput(OutputModel):
    """`work/input.json`: what the agent phase gets."""

    round_: RoundInput
    source: Path
    tally: AttemptContext


class DraftOutput(OutputModel):
    """`out/draft.json`: the draft of the model, or the failure of its call."""

    item: int
    draft: RoundDraft | None = None
    failure: ModelFailure | None = None
    tally: AttemptContext


class DecidedState(OutputModel):
    """`state/decision.json`: the draft as `read` took it, and what code decided on it. `ended` is
    the result of a round whose job failed. The check-out of the item is `unit` with `attempt`."""

    item: int
    draft: RoundDraft | None = None
    decision: RoundDecision | None = None
    ended: RefinedItem | None = None
    failure: ModelFailure | None = None
    unit: str | None = None
    attempt: int | None = None
    snapshots: dict[str, IntakeSnapshot] = Field(default_factory=dict)
    tally: AttemptContext


class ReviewInput(OutputModel):
    """`work/review.json`: what the judge phase gets."""

    round_: RoundInput
    decision: RoundDecision
    snapshots: dict[str, IntakeSnapshot]
    source: Path
    tally: AttemptContext


class ReviewOutput(OutputModel):
    """`verdict/review.json`: the review with the intake answers of each deferred part, in their
    order, or the failure of a model call."""

    item: int
    review: RoundReview | None = None
    failure: ModelFailure | None = None
    intake: list[IntakeAnswers] = Field(default_factory=list)
    tally: AttemptContext

    @model_validator(mode="after")
    def _verdict_is_of_the_findings(self) -> Self:
        """The review refuses a proposal for its open findings only (`refine_judge.judge`)."""
        if self.review is not None:
            findings = self.review.findings
            expected = JudgeVerdict.REFUSED if findings else JudgeVerdict.APPROVED
            if self.review.verdict is not expected:
                raise ValueError(f"The verdict does not agree with {len(findings)} finding(s)")
        return self


@dataclass(frozen=True)
class PhaseReport:
    """What a phase before `publish` did, for the log of its container."""

    item: int
    result: str


def _read[T: OutputModel](
    folders: RunFolders, folder: Path, name: str, model: type[T], *, limit: int
) -> T:
    data = read_run_file(folders, folder, name, limit=limit)
    try:
        return model.model_validate_json(data)
    except ValidationError as exc:
        # The text of the error holds the input, so the message gives only the count.
        raise PhaseOutputError(
            f"The file `{name}` is not of its model: {exc.error_count()} error(s)"
        ) from None


def _read_trusted[T: OutputModel](
    folders: RunFolders, folder: Path, name: str, model: type[T]
) -> T:
    limit = CONST_ROADMAP_REFINE_STATE_MAX_BYTES
    return _read(folders, folder, name, model, limit=limit)


def _read_answer[T: DraftOutput | ReviewOutput](
    folders: RunFolders, folder: Path, name: str, model: type[T], item: int
) -> T:
    """The output of a model phase, which must be for `item`."""
    limit = CONST_ROADMAP_PHASE_JSON_MAX_BYTES
    answer = _read(folders, folder, name, model, limit=limit)
    if answer.item != item:
        raise PhaseOutputError(f"The file `{name}` names another item than #{item}")
    return answer


def _state(folders: RunFolders, repo: str, item: int) -> PreparedState:
    state = _read_trusted(folders, folders.state, CONST_ROADMAP_PHASE_STATE_FILE, PreparedState)
    if (state.repo, state.item) != (repo, item):
        raise PhaseOutputError(f"The state of the run is not for {repo}#{item}")
    return state


def prepare_refine(
    store: RoadmapStore,
    folders: RunFolders,
    *,
    repo: str,
    item: int,
    actor: str | None,
    clone: Callable[[Path], Path],
) -> PhaseReport:
    """Run the rules of a round for `item` and read what its round needs. `clone` gives the
    checkout of the repository in a folder that each phase mounts."""
    folders.make()
    source = clone(folders.work).resolve()
    with attempt_context() as tally:
        selection = engine.select_refine_round(
            store, repo=repo, source=source, job_item=item, actor=actor
        )
        read: RefinedItem | RoundInput | None = None
        for candidate in selection.candidates:
            try:
                read = engine.read_round(
                    store,
                    candidate,
                    repo=repo,
                    source=source,
                    sha=selection.sha,
                    web=engine.web_search_of(store),
                    max_context_tokens=engine.context_cap(),
                    frames=selection.frames,
                    actor=actor,
                    comments_of=engine.cached_comments_reader(store, selection.comments),
                    reads=selection.reads,
                    files=BlobReader(source, selection.sha),
                )
            except GitHubNotAnIssueError as gone:
                gone.require_issue(item)
        round_ = read if isinstance(read, RoundInput) else None
        state = PreparedState(
            item=item,
            repo=repo,
            source=source,
            sha=selection.sha,
            waiting=selection.waiting,
            early=read if isinstance(read, RefinedItem) else None,
            round_=round_,
            tally=tally.paused(),
        )
    write_json(folders.state / CONST_ROADMAP_PHASE_STATE_FILE, state)
    if round_ is None:
        return PhaseReport(item, "no model call")
    given = DraftInput(round_=round_, source=source, tally=state.tally)
    write_json(folders.work / CONST_ROADMAP_PHASE_INPUT_FILE, given)
    return PhaseReport(item, "ready for the model")


def agent_refine(
    folders: RunFolders, *, client: Any = None, investigator: Any = None
) -> PhaseReport | None:
    """Run the proposal model and the investigation, or nothing when `prepare` gave no input. It
    refuses to start when the environment holds a GitHub credential."""
    require_agent_no_github_credentials(error_cls=RoadmapRefineError)
    if not os.path.lexists(folders.work / CONST_ROADMAP_PHASE_INPUT_FILE):
        return None
    given = _read_trusted(folders, folders.work, CONST_ROADMAP_PHASE_INPUT_FILE, DraftInput)
    round_ = given.round_
    draft: RoundDraft | None = None
    failure: ModelFailure | None = None
    with attempt_context(given.tally) as tally, _run_context(round_.item):
        try:
            draft = engine.draft_round(
                round_,
                source=given.source,
                client=client or get_llm_client(task="refine"),
                investigator=investigator,
            )
        except AIClientError as exc:
            failure = ModelFailure.of(round_.item, round_.repo, exc)
        output = DraftOutput(
            item=round_.item.number, draft=draft, failure=failure, tally=tally.paused()
        )
    write_json(folders.make_out() / CONST_ROADMAP_REFINE_DRAFT_FILE, output)
    return PhaseReport(output.item, "draft" if failure is None else failure.error)


def _run_context(item: Item) -> Any:
    """The run identifier of the model calls of the unit, as a round in one process gives it."""
    return ensure_agent_run_context("refine", item.number, run_attempt(item, CheckoutJob.REFINE))


def read_refine(
    store: RoadmapStore, folders: RunFolders, *, repo: str, item: int
) -> PhaseReport | None:
    """Decide on the draft with code and the state of the roadmap, and read what the review
    needs, or do nothing when `prepare` ended the round."""
    state = _state(folders, repo, item)
    if (round_ := state.round_) is None:
        return None
    drafted = _read_answer(folders, folders.out, CONST_ROADMAP_REFINE_DRAFT_FILE, DraftOutput, item)
    store = UnitWrites.of(store, item)
    writer = RefineWriter(store, repo)
    decided: RefinedItem | RoundDecision | None = None
    snapshots: dict[str, IntakeSnapshot] = {}
    with attempt_context(drafted.tally) as tally:
        if drafted.draft is not None:
            try:
                decided = _decide(store, round_, drafted.draft, state.source, writer)
            except GitHubNotAnIssueError as gone:
                gone.require_issue(item)
        elif drafted.failure is None:
            raise PhaseOutputError("The agent phase gave no draft and no failure")
        decision = decided if isinstance(decided, RoundDecision) else None
        if decision is not None:
            snapshots = intake_snapshots(store, decision.parts, repo=repo)
        output = DecidedState(
            item=item,
            draft=drafted.draft,
            decision=decision,
            ended=decided if isinstance(decided, RefinedItem) else None,
            failure=drafted.failure,
            unit=writer.held_unit(item),
            attempt=writer.current_item_attempt(item),
            snapshots=snapshots,
            tally=tally.paused(),
        )
    write_json(folders.state / CONST_ROADMAP_REFINE_DECISION_FILE, output)
    if decision is None or not decision.reviewed:
        return PhaseReport(item, "no review")
    given = ReviewInput(
        round_=round_,
        decision=decision,
        snapshots=snapshots,
        source=state.source,
        tally=output.tally,
    )
    write_json(folders.work / CONST_ROADMAP_REFINE_REVIEW_FILE, given)
    return PhaseReport(item, "ready for the review")


def intake_snapshots(
    store: RoadmapStore, parts: tuple[DeferralPart, ...], *, repo: str
) -> dict[str, IntakeSnapshot]:
    """What intake reads of the repository of each part before it asks the model."""
    snapshots: dict[str, IntakeSnapshot] = {}
    stores: dict[str, RoadmapStore] = {}
    for part in parts:
        snapshot = snapshots.setdefault(part.repo, IntakeSnapshot())
        with engine.deferred_store_for(store, part.repo, item_repo=repo, cache=stores) as target:
            snapshot.read(target, part.candidate, repo=part.repo)
    return snapshots


def _decide(
    store: RoadmapStore, round_: RoundInput, draft: RoundDraft, source: Path, writer: RefineWriter
) -> RefinedItem | RoundDecision:
    open_items = store.open_items()
    graph = engine.DependencyGraph.of(open_items, tree=ItemTree(store.items))
    return engine.decide_round(
        store,
        round_,
        draft,
        source=source,
        graph=graph,
        open_numbers=graph.open_numbers,
        begin_work=writer.begin_item,
        comments_of=engine.cached_comments_reader(store, None),
        tracked_paths=None,
        reads=engine.blocker_reads(),
        files=BlobReader(source, round_.sha),
    )


def judge_refine(
    folders: RunFolders,
    *,
    verifier: Callable[[], StageClient] | None = None,
    intake_model: IntakeModel | None = None,
) -> PhaseReport | None:
    """Run the review of the decided round, and for a round that it approves the intake calls of
    each deferred part, or nothing when `read` gave no input. It refuses to start when the
    environment holds a GitHub credential."""
    require_agent_no_github_credentials(error_cls=RoadmapRefineError)
    if not os.path.lexists(folders.work / CONST_ROADMAP_REFINE_REVIEW_FILE):
        return None
    given = _read_trusted(folders, folders.work, CONST_ROADMAP_REFINE_REVIEW_FILE, ReviewInput)
    round_, decision = given.round_, given.decision
    review: RoundReview | None = None
    failure: ModelFailure | None = None
    intake: list[IntakeAnswers] = []
    with attempt_context(given.tally) as tally, _run_context(round_.item):
        try:
            review = engine.review_round(
                round_,
                decision,
                source=given.source,
                verifier=verifier or partial(get_task_model, "refine_review"),
            )
            if not review.findings:
                intake = intake_answers(decision.parts, given.snapshots, intake_model)
        except AIClientError as exc:
            review, failure = None, ModelFailure.of(round_.item, round_.repo, exc)
        output = ReviewOutput(
            item=round_.item.number,
            review=review,
            failure=failure,
            intake=intake,
            tally=tally.paused(),
        )
    write_json(
        folders.make_out(_verdict_folder(folders)) / CONST_ROADMAP_REFINE_REVIEW_FILE, output
    )
    return PhaseReport(output.item, "reviewed" if failure is None else failure.error)


def _verdict_folder(folders: RunFolders) -> Path:
    return folders.root / CONST_ROADMAP_REFINE_VERDICT_DIR


def intake_answers(
    parts: tuple[DeferralPart, ...],
    snapshots: Mapping[str, IntakeSnapshot],
    model: IntakeModel | None,
) -> list[IntakeAnswers]:
    """The answers of the intake model for each part, up to the first part that has no place."""
    if not parts:
        return []
    model = model or build_intake_model()
    answers: list[IntakeAnswers] = []
    for part in parts:
        asked, placed = ask_model(snapshots[part.repo], part.candidate, repo=part.repo, model=model)
        answers.append(asked)
        if not placed:
            break
    return answers


def publish_refine(store: RoadmapStore, folders: RunFolders, *, repo: str, item: int) -> RefinePlan:
    """Write the result of the unit as a round writes it, only on `item` and on the issues of its
    deferred parts (`UnitWrites`), and fail when a model call or a write failed."""
    state = _state(folders, repo, item)
    decided = _decided(folders, state)
    judged = _judged(folders, decided)
    store = UnitWrites.of(store, item)
    writer = RefineWriter(store, repo)
    writer.begin(int(state.early is not None or state.round_ is not None))
    if decided is not None:
        writer.hold(item, decided.unit, decided.attempt)
    refined: list[RefinedItem] = []
    failed: list[RefineFailure] = []
    with attempt_context((judged or decided or state).tally):
        outputs = (part for part in (judged, decided) if part is not None)
        failure = next((part.failure for part in outputs if part.failure is not None), None)
        if failure is not None and state.round_ is not None:
            failed.append(failure.for_item(state.round_.item))
            if failure.credentials:
                writer.refuse_key(failed[0])
                raise AICredentialsError(
                    MESSAGES.roadmap.refine_phase_key_refused.format(error=failure.error)
                )
            writer.settle(failed[0])
        elif (result := _result(store, state, decided, judged)) is not None:
            refined.append(result)
            writer.settle(result)
    plan = RefinePlan(
        repo=repo,
        sha=state.sha,
        refined_items=refined,
        waiting_items=state.waiting,
        failed_items=failed,
        web_search_off=None if state.round_ is None else state.round_.web.off_reason,
    )
    writer.write_waiting(plan)
    writer.end()
    writer.raise_for_failures()
    return plan


def _decided(folders: RunFolders, state: PreparedState) -> DecidedState | None:
    """What `read` decided, or None when `prepare` ended the round."""
    if state.round_ is None:
        return None
    name = CONST_ROADMAP_REFINE_DECISION_FILE
    decided = _read_trusted(folders, folders.state, name, DecidedState)
    if decided.item != state.item:
        raise PhaseOutputError("The decision of the run is for another item")
    return decided


def _judged(folders: RunFolders, decided: DecidedState | None) -> ReviewOutput | None:
    """What `judge` answered, or None when `read` asked for no review."""
    if decided is None or decided.decision is None or not decided.decision.reviewed:
        return None
    folder, name = _verdict_folder(folders), CONST_ROADMAP_REFINE_REVIEW_FILE
    return _read_answer(folders, folder, name, ReviewOutput, decided.item)


def _result(
    store: RoadmapStore,
    state: PreparedState,
    decided: DecidedState | None,
    judged: ReviewOutput | None,
) -> RefinedItem | None:
    """The result of a unit in which each model call gave an answer. It is None for an item that
    the rules make wait, and for an issue that is gone."""
    if state.round_ is None or decided is None:
        return state.early
    if decided.decision is None or decided.draft is None:
        return decided.ended
    if judged is not None and judged.review is None:
        raise PhaseOutputError("The judge phase gave no review and no failure")
    try:
        return engine.finish_round(
            store,
            state.round_,
            decided.draft,
            decided.decision,
            (judged and judged.review) or RoundReview(),
            source=state.source,
            frames=engine.frames_of(store.open_items()),
            plan_part=replay_planner(
                decided.snapshots, judged.intake if judged is not None else []
            ),
            service_repos=engine.blocker_reads().service_repos,
            files=BlobReader(state.source, state.sha),
        )
    except GitHubNotAnIssueError as gone:
        gone.require_issue(state.item)
        return None


def replay_planner(
    snapshots: Mapping[str, IntakeSnapshot], intake: list[IntakeAnswers]
) -> engine.DeferralPlanner:
    """The planner of the deferred parts that gives each part, in order, the answers of the judge
    phase, and lets the unit write to an issue that a stopped unit filed for the part."""
    answers = iter(intake)

    def plan(store: RoadmapStore, part: DeferralPart) -> IntakePlan:
        given = next(answers, None) or IntakeAnswers()
        made = replayed_plan(store, snapshots[part.repo], part.candidate, given, repo=part.repo)
        for decision in made.decisions:
            if isinstance(store, UnitWrites) and decision.subject.number is not None:
                store.adopt(decision.subject.number)
        return made

    return plan


__all__ = [
    "DecidedState",
    "DraftInput",
    "DraftOutput",
    "ModelFailure",
    "PhaseReport",
    "PreparedState",
    "ReviewInput",
    "ReviewOutput",
    "agent_refine",
    "judge_refine",
    "prepare_refine",
    "publish_refine",
    "read_refine",
]
