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

`roadmap.refine.branch_runs` above 1 gives the unit more than one proposal run (#11390). `prepare`
reads the value, so each phase of the unit works with the same one. `agent` makes the runs at the
same time, each with a client, a tally and an output of its own, and waits
`CONST_ROADMAP_REFINE_RUN_SECONDS` for them. `read` checks each proposal, and a run that failed,
that is late or whose proposal fails a check of code is not used. `judge` compares the usable
proposals when there are two or more, and goes on with the one that it takes. `publish` writes that
one, or the failure of the unit when no run is usable. The unit is one attempt: one check-out, one
slot of its lane and one result line with the spend of all runs.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from functools import cache, partial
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
    CONST_ROADMAP_REFINE_RUN_SECONDS,
    CONST_ROADMAP_REFINE_STATE_MAX_BYTES,
    CONST_ROADMAP_REFINE_VERDICT_DIR,
)
from devops_cli.config.settings import load_settings
from devops_cli.exceptions import DevOpsCLIError
from devops_cli.exceptions.git import GitHubNotAnIssueError
from devops_cli.exceptions.roadmap import PhaseOutputError, RoadmapRefineError
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.agent_run import ensure_agent_run_context
from devops_cli.roadmap.checkout import CheckoutJob, run_attempt
from devops_cli.roadmap.failure import FailureClass, StepName, failure_class_of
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
from devops_cli.roadmap.phases.parallel import RunEnd, runs_at_once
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
from devops_cli.roadmap.refine.refine_judge import choose_proposal
from devops_cli.roadmap.refine.unit_writes import UnitWrites
from devops_cli.roadmap.stores.store import ItemTree, JudgeVerdict

if TYPE_CHECKING:
    from devops_cli.roadmap.stage.stage import StageClient
    from devops_cli.roadmap.stores.store import Item, RoadmapStore

logger = logging.getLogger(__name__)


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
    branch_runs: int = Field(default=1, ge=1)
    tally: AttemptContext


class DraftInput(OutputModel):
    """`work/input.json`: what the agent phase gets."""

    round_: RoundInput
    source: Path
    branch_runs: int = Field(default=1, ge=1)


class DraftOutput(OutputModel):
    """`out/draft.json`, or `out/draft-<run>.json` for the proposal runs after the first one: the
    draft of the model, or the failure of its call. `late` marks the failure of a run that did not
    end in time, whose `tally` lacks the call that was open."""

    item: int
    draft: RoundDraft | None = None
    failure: ModelFailure | None = None
    late: bool = False
    tally: AttemptContext


class DecidedState(OutputModel):
    """`state/decision.json`: for each usable proposal run, its draft as `read` took it and what
    code decided on it. With no usable run, `ended` is the result of a round whose job failed, or
    `failure` the failed model call. The check-out of the item is `unit` with `attempt`."""

    item: int
    drafts: dict[int, RoundDraft] = Field(default_factory=dict)
    decisions: dict[int, RoundDecision] = Field(default_factory=dict)
    late_runs: int = 0
    ended: RefinedItem | None = None
    failure: ModelFailure | None = None
    unit: str | None = None
    attempt: int | None = None
    snapshots: dict[str, IntakeSnapshot] = Field(default_factory=dict)
    tally: AttemptContext


class ReviewInput(OutputModel):
    """`work/review.json`: what the judge phase gets, with the decision on each usable run."""

    round_: RoundInput
    decisions: dict[int, RoundDecision]
    snapshots: dict[str, IntakeSnapshot]
    source: Path
    tally: AttemptContext


class ReviewOutput(OutputModel):
    """`verdict/review.json`: the proposal run that the unit takes, its review with the intake
    answers of each deferred part, in their order, or the failure of a model call. A proposal that
    waits for a person or for another item has no review."""

    item: int
    run: int | None = None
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
    late_runs: int = 0


def draft_file(run: int) -> str:
    """The output file of the proposal run `run`, which counts from 1."""
    name = Path(CONST_ROADMAP_REFINE_DRAFT_FILE)
    return name.name if run == 1 else f"{name.stem}-{run}{name.suffix}"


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
            branch_runs=load_settings().roadmap.refine.branch_runs,
            tally=tally.paused(),
        )
    write_json(folders.state / CONST_ROADMAP_PHASE_STATE_FILE, state)
    if round_ is None:
        return PhaseReport(item, "no model call")
    given = DraftInput(round_=round_, source=source, branch_runs=state.branch_runs)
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
    if given.branch_runs == 1:
        with attempt_context() as tally:
            made = client or get_llm_client(task="refine")
            outputs = [_drafted(given, made, investigator, tally)]
    else:
        outputs = _draft_runs(given, client, investigator)
    out = folders.make_out()
    for run, output in enumerate(outputs, start=1):
        write_json(out / draft_file(run), output)
    results = ["draft" if output.failure is None else output.failure.error for output in outputs]
    return PhaseReport(
        given.round_.item.number,
        ", ".join(results),
        late_runs=sum(output.late for output in outputs),
    )


def _drafted(
    given: DraftInput, client: Any, investigator: Any, tally: AttemptContext
) -> DraftOutput:
    """The output of one proposal run, whose spend is in the open `tally`."""
    round_ = given.round_
    draft: RoundDraft | None = None
    failure: ModelFailure | None = None
    with _run_context(round_.item):
        try:
            draft = engine.draft_round(
                round_, source=given.source, client=client, investigator=investigator
            )
        except AIClientError as exc:
            failure = ModelFailure.of(round_.item, round_.repo, exc)
    return DraftOutput(item=round_.item.number, draft=draft, failure=failure, tally=tally.paused())


def _draft_runs(given: DraftInput, client: Any, investigator: Any) -> list[DraftOutput]:
    """The output of each proposal run, made at the same time. The runs send the same prompt, so
    their clients read no cached reply. An error that would end a unit with one run ends this unit
    only when each run has one."""

    def draft(tally: AttemptContext) -> DraftOutput:
        made = client or get_llm_client(task="refine", cache_enabled=False)
        return _drafted(given, made, investigator, tally)

    ends = runs_at_once(draft, count=given.branch_runs, seconds=CONST_ROADMAP_REFINE_RUN_SECONDS)
    errors = [end.error for end in ends if end.error is not None]
    if len(errors) == len(ends):
        raise errors[0]
    return [_run_output(given.round_, run, end) for run, end in enumerate(ends, start=1)]


def _run_output(round_: RoundInput, run: int, end: RunEnd[DraftOutput]) -> DraftOutput:
    """What `read` gets of a proposal run: its output, or the failure of a run that has none."""
    if end.result is not None:
        return end.result
    failure = ModelFailure(error="ProposalRunLate", failure_class=FailureClass.TIMEOUT)
    if (error := end.error) is not None:
        known = failure_class_of(error) if isinstance(error, DevOpsCLIError) else None
        failure = ModelFailure(
            error=type(error).__name__, failure_class=known or FailureClass.CI_INFRA
        )
    logger.warning(
        MESSAGES.roadmap.refine_run_unused.format(
            run=run, number=round_.item.number, repo=round_.repo, error=failure.error
        )
    )
    return DraftOutput(item=round_.item.number, failure=failure, late=end.late, tally=end.tally)


def _run_context(item: Item) -> Any:
    """The run identifier of the model calls of the unit, as a round in one process gives it."""
    return ensure_agent_run_context("refine", item.number, run_attempt(item, CheckoutJob.REFINE))


def read_refine(
    store: RoadmapStore, folders: RunFolders, *, repo: str, item: int
) -> PhaseReport | None:
    """Decide on the draft of each proposal run with code and the state of the roadmap, and read
    what the review needs, or do nothing when `prepare` ended the round."""
    state = _state(folders, repo, item)
    if (round_ := state.round_) is None:
        return None
    drafted = {
        run: _read_answer(folders, folders.out, draft_file(run), DraftOutput, item)
        for run in range(1, state.branch_runs + 1)
    }
    if any(output.draft is None and output.failure is None for output in drafted.values()):
        raise PhaseOutputError("The agent phase gave no draft and no failure")
    drafts = {run: out.draft for run, out in drafted.items() if out.draft is not None}
    failures = [output.failure for output in drafted.values() if output.failure is not None]
    store = UnitWrites.of(store, item)
    writer = RefineWriter(store, repo)
    decided: dict[int, RefinedItem | RoundDecision] = {}
    with attempt_context(state.tally.joined(*(out.tally for out in drafted.values()))) as tally:
        try:
            decided = _decide(store, round_, drafts, state.source, writer)
        except GitHubNotAnIssueError as gone:
            gone.require_issue(item)
            failures = []
        decisions = {run: end for run, end in decided.items() if isinstance(end, RoundDecision)}
        ended = [end for end in decided.values() if isinstance(end, RefinedItem)]
        parts = tuple(part for decision in decisions.values() for part in decision.parts)
        snapshots = intake_snapshots(store, parts, repo=repo)
        # With no usable run, the unit ends as one run would: a job that failed on the item comes
        # first, and a refused key, which writes nothing on the item, comes last.
        failures.sort(key=lambda failure: failure.credentials)
        output = DecidedState(
            item=item,
            drafts={run: drafts[run] for run in decisions},
            decisions=decisions,
            late_runs=sum(output.late for output in drafted.values()),
            ended=ended[0] if ended and not decisions else None,
            failure=failures[0] if failures and not decided else None,
            unit=writer.held_unit(item),
            attempt=writer.current_item_attempt(item),
            snapshots=snapshots,
            tally=tally.paused(),
        )
    write_json(folders.state / CONST_ROADMAP_REFINE_DECISION_FILE, output)
    if not _asks_judge(output):
        return PhaseReport(item, "no review")
    given = ReviewInput(
        round_=round_,
        decisions=decisions,
        snapshots=snapshots,
        source=state.source,
        tally=output.tally,
    )
    write_json(folders.work / CONST_ROADMAP_REFINE_REVIEW_FILE, given)
    return PhaseReport(item, "ready for the review")


def _asks_judge(decided: DecidedState) -> bool:
    """Whether `judge` has work: proposals to compare, or a proposal to review."""
    decisions = decided.decisions
    return len(decisions) > 1 or any(decision.reviewed for decision in decisions.values())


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
    store: RoadmapStore,
    round_: RoundInput,
    drafts: Mapping[int, RoundDraft],
    source: Path,
    writer: RefineWriter,
) -> dict[int, RefinedItem | RoundDecision]:
    """What code decides on each draft. The drafts share the reads of the roadmap, and the first
    one that a review must judge checks the item out."""
    if not drafts:
        return {}
    open_items = store.open_items()
    graph = engine.DependencyGraph.of(open_items, tree=ItemTree(store.items))
    begin_work = cache(writer.begin_item)
    comments_of = engine.cached_comments_reader(store, None)
    reads = engine.blocker_reads()
    files = BlobReader(source, round_.sha)
    return {
        run: engine.decide_round(
            store,
            round_,
            draft,
            source=source,
            graph=graph,
            open_numbers=graph.open_numbers,
            begin_work=begin_work,
            comments_of=comments_of,
            tracked_paths=None,
            reads=reads,
            files=files,
        )
        for run, draft in drafts.items()
    }


def judge_refine(
    folders: RunFolders,
    *,
    verifier: Callable[[], StageClient] | None = None,
    intake_model: IntakeModel | None = None,
) -> PhaseReport | None:
    """Take one of the usable proposals, run its review, and for a round that the review approves
    the intake calls of each deferred part, or nothing when `read` gave no input. It refuses to
    start when the environment holds a GitHub credential."""
    require_agent_no_github_credentials(error_cls=RoadmapRefineError)
    if not os.path.lexists(folders.work / CONST_ROADMAP_REFINE_REVIEW_FILE):
        return None
    given = _read_trusted(folders, folders.work, CONST_ROADMAP_REFINE_REVIEW_FILE, ReviewInput)
    round_ = given.round_
    run: int | None = None
    review: RoundReview | None = None
    failure: ModelFailure | None = None
    intake: list[IntakeAnswers] = []
    with attempt_context(given.tally) as tally, _run_context(round_.item):
        try:
            run = _chosen_run(given)
            decision = given.decisions[run]
            if decision.reviewed:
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
            run=run,
            review=review,
            failure=failure,
            intake=intake,
            tally=tally.paused(),
        )
    write_json(
        folders.make_out(_verdict_folder(folders)) / CONST_ROADMAP_REFINE_REVIEW_FILE, output
    )
    return PhaseReport(output.item, "reviewed" if failure is None else failure.error)


def _chosen_run(given: ReviewInput) -> int:
    """The proposal run that the unit takes: the only usable one, or the one that the comparison
    takes."""
    if len(given.decisions) == 1:
        return next(iter(given.decisions))
    client = get_llm_client(task="refine_review")
    return choose_proposal(client, given.round_, given.decisions)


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
    writer = RefineWriter(store, repo, runs=_run_counts(state, decided))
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


def _run_counts(state: PreparedState, decided: DecidedState | None) -> dict[str, int]:
    """The counts of the proposal runs in the result line. A line with a late run lacks the tokens
    of the model call that was open at the limit."""
    counts = {"branch_runs": state.branch_runs}
    if state.branch_runs > 1 and decided is not None:
        counts |= {"usable_runs": len(decided.decisions), "late_runs": decided.late_runs}
    return counts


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
    if decided is None or not _asks_judge(decided):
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
    if not decided.decisions:
        return decided.ended
    run = _taken_run(decided, judged)
    decision = decided.decisions[run]
    review = None if judged is None else judged.review
    if decision.reviewed is not (review is not None):
        raise PhaseOutputError("The judge phase gave no answer that fits the proposal it took")
    try:
        return engine.finish_round(
            store,
            state.round_,
            decided.drafts[run],
            decision,
            review or RoundReview(),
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


def _taken_run(decided: DecidedState, judged: ReviewOutput | None) -> int:
    """The usable proposal run that `judge` took, or the only one when `judge` had no work."""
    run = next(iter(decided.decisions)) if judged is None else judged.run
    if run is None or run not in decided.decisions:
        raise PhaseOutputError("The judge phase took no usable proposal run")
    return run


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
    "draft_file",
    "judge_refine",
    "prepare_refine",
    "publish_refine",
    "read_refine",
]
