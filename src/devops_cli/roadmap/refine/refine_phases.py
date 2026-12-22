"""Ordered five-phase execution for the refine unit (#10265, ADR 0061).

The refine round runs as five ordered containers sharing a run folder:
- `prepare`: reads issue context, comments, frames, and checkouts; writes `work/input.json` and
  private `state/state.json`.
- `agent`: holds only the model key, enforces `require_agent_no_github_credentials()` before any
  model call, makes no GitHub request, runs proposal and investigation (`refine_investigation`),
  and writes typed `RefineAgentOutput` (`RefineReply` / `RefinementProposal`) to
  `out/proposal.json`.
- `read`: holds GitHub App credentials, reads dependencies, cycles, release blockers, and pull
  request files referenced by the proposal, and writes typed `RefineReadOutput` to `work/read.json`.
- `judge`: holds only the model key, enforces `require_agent_no_github_credentials()` before any
  model call, makes no GitHub request, reviews Ready proposals, and writes typed
  `RefineJudgeOutput` (including serialized `RefinedItem` summary) to `out/judge.json`.
- `publish`: validates typed files via `read_run_file`, refuses any write for another item or any
  undeclared write kind, and applies capped declared writes.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any, Final

from pydantic import Field, ValidationError

from devops_cli.config.constants import CONST_ROADMAP_PHASE_JSON_MAX_BYTES
from devops_cli.exceptions.roadmap import PhaseOutputError, RoadmapImplementError
from devops_cli.roadmap.phases.files import OutputModel, RunFolders, read_run_file, write_json
from devops_cli.roadmap.phases.guard import require_agent_no_github_credentials
from devops_cli.roadmap.refine.refine import RefinedItem, RefinementProposal, RefineReply

REFINE_INPUT_FILE: Final[str] = "input.json"
REFINE_STATE_FILE: Final[str] = "state.json"
REFINE_PROPOSAL_FILE: Final[str] = "proposal.json"
REFINE_READ_FILE: Final[str] = "read.json"
REFINE_JUDGE_FILE: Final[str] = "judge.json"


class RefinePhase(StrEnum):
    """Execution phase of `devops roadmap refine --job-item --phase`."""

    PREPARE = "prepare"
    AGENT = "agent"
    READ = "read"
    JUDGE = "judge"
    PUBLISH = "publish"


class RefineWriteKind(StrEnum):
    """Write kinds that the refine job may declare and apply in `publish`."""

    COMMENT = "comment"
    RESULT_SECTION = "result_section"
    DEFERRAL = "deferral"
    LABEL = "label"


DEFAULT_REFINE_WRITES: Final[tuple[RefineWriteKind, ...]] = (
    RefineWriteKind.COMMENT,
    RefineWriteKind.RESULT_SECTION,
    RefineWriteKind.DEFERRAL,
    RefineWriteKind.LABEL,
)


class RefinePrepareInput(OutputModel):
    """Typed context written by `prepare` to `work/input.json` for `agent` and `judge`."""

    repo: str
    item: int = Field(ge=1)
    title: str
    body: str
    comments: tuple[str, ...] = ()
    frames: tuple[str, ...] = ()
    stage_return: str | None = None
    owner_answer: str | None = None
    actor: str | None = None
    base_sha: str | None = None


class RefineState(OutputModel):
    """Private state written by `prepare` (and updated by `read`) to `state/state.json`."""

    repo: str
    item: int = Field(ge=1)
    body_hash: str
    actor: str | None = None
    declared_writes: tuple[RefineWriteKind, ...] = DEFAULT_REFINE_WRITES
    max_writes: int = Field(default=8, ge=0)
    open_dependencies: tuple[int, ...] = ()
    release_block: str | None = None


class RefineAgentOutput(OutputModel):
    """Typed output written by `agent` to `out/proposal.json`."""

    item: int = Field(ge=1)
    reply: RefineReply | None = None
    proposal: RefinementProposal | None = None
    status: str = "proposed"


class RefineReadOutput(OutputModel):
    """Typed dependency/blocker reads written by `read` to `work/read.json`."""

    item: int = Field(ge=1)
    open_dependencies: tuple[int, ...] = ()
    suspected_blockers: tuple[str, ...] = ()
    release_block: str | None = None
    ready_for_judge: bool = False
    pull_files: dict[str, tuple[str, ...]] = Field(default_factory=dict)


class RefineWriteOp(OutputModel):
    """One capped typed write op proposed for `publish`."""

    item: int = Field(ge=1)
    kind: RefineWriteKind
    payload: dict[str, Any] = Field(default_factory=dict)


class RefineJudgeOutput(OutputModel):
    """Typed output written by `judge` to `out/judge.json`."""

    item: int = Field(ge=1)
    approved: bool = False
    verdict: str = "pending"
    findings: tuple[str, ...] = ()
    refined_summary: dict[str, Any] = Field(default_factory=dict)
    writes: tuple[RefineWriteOp, ...] = ()


@dataclass(frozen=True)
class RefinePublishResult:
    """Summary of writes validated and applied by `publish`."""

    item: int
    applied: tuple[RefineWriteOp, ...]
    dry_run: bool = False


def serialize_refined_item(refined: RefinedItem) -> dict[str, Any]:
    """Extract a safe JSON-serializable summary of a `RefinedItem` for `judge.json`."""
    return {
        "number": refined.item.number,
        "title": refined.item.title,
        "next_step": refined.next_step.value,
        "has_proposal": refined.proposal is not None,
    }


def _read_typed[T: OutputModel](folders: RunFolders, folder: Path, name: str, model: type[T]) -> T:
    data = read_run_file(folders, folder, name, limit=CONST_ROADMAP_PHASE_JSON_MAX_BYTES)
    try:
        return model.model_validate_json(data)
    except ValidationError as exc:
        raise PhaseOutputError(
            f"The file `{name}` is not of its model: {exc.error_count()} error(s)"
        ) from exc


def run_prepare_phase(
    folders: RunFolders,
    *,
    repo: str,
    item: int,
    read_context: Callable[[], tuple[RefinePrepareInput, str]],
    declared_writes: Sequence[RefineWriteKind] = DEFAULT_REFINE_WRITES,
    max_writes: int = 8,
    actor: str | None = None,
) -> tuple[RefinePrepareInput, RefineState]:
    """Run `prepare`: write `work/input.json` and private `state/state.json`."""
    folders.make()
    prepared, body_hash = read_context()
    if prepared.item != item or prepared.repo != repo:
        raise PhaseOutputError(
            f"Refine prepare context mismatch: expected {repo}#{item}, got {prepared.repo}#{prepared.item}"
        )
    state = RefineState(
        repo=repo,
        item=item,
        body_hash=body_hash,
        actor=actor or prepared.actor,
        declared_writes=tuple(declared_writes),
        max_writes=max_writes,
    )
    write_json(folders.work / REFINE_INPUT_FILE, prepared)
    write_json(folders.state / REFINE_STATE_FILE, state)
    return prepared, state


def run_agent_phase(
    folders: RunFolders,
    *,
    propose_fn: Callable[[RefinePrepareInput], RefineAgentOutput],
) -> RefineAgentOutput:
    """Run `agent`: refuse any GitHub credential before calling `propose_fn`, write `out/proposal.json`."""
    require_agent_no_github_credentials(error_cls=RoadmapImplementError)
    prepared = _read_typed(folders, folders.work, REFINE_INPUT_FILE, RefinePrepareInput)
    output = propose_fn(prepared)
    if output.item != prepared.item:
        raise PhaseOutputError(
            f"Refine agent output item {output.item} does not match input item {prepared.item}"
        )
    if not folders.out.exists():
        folders.make_out()
    write_json(folders.out / REFINE_PROPOSAL_FILE, output)
    return output


def run_read_phase(
    folders: RunFolders,
    *,
    read_deps_fn: Callable[[RefineState, RefineAgentOutput], RefineReadOutput],
) -> RefineReadOutput:
    """Run `read`: load state and proposal, read dependencies/blockers, write `work/read.json`."""
    state = _read_typed(folders, folders.state, REFINE_STATE_FILE, RefineState)
    proposal = _read_typed(folders, folders.out, REFINE_PROPOSAL_FILE, RefineAgentOutput)
    if proposal.item != state.item:
        raise PhaseOutputError(
            f"Refine read saw proposal for item {proposal.item}, expected {state.item}"
        )
    read_out = read_deps_fn(state, proposal)
    if read_out.item != state.item:
        raise PhaseOutputError(
            f"Refine read output item {read_out.item} does not match state item {state.item}"
        )
    updated_state = state.model_copy(
        update={
            "open_dependencies": read_out.open_dependencies,
            "release_block": read_out.release_block,
        }
    )
    write_json(folders.work / REFINE_READ_FILE, read_out)
    write_json(folders.state / REFINE_STATE_FILE, updated_state)
    return read_out


def run_judge_phase(
    folders: RunFolders,
    *,
    judge_fn: Callable[
        [RefinePrepareInput, RefineAgentOutput, RefineReadOutput], RefineJudgeOutput
    ],
) -> RefineJudgeOutput:
    """Run `judge`: refuse any GitHub credential before calling `judge_fn`, write `out/judge.json`."""
    require_agent_no_github_credentials(error_cls=RoadmapImplementError)
    prepared = _read_typed(folders, folders.work, REFINE_INPUT_FILE, RefinePrepareInput)
    proposal = _read_typed(folders, folders.out, REFINE_PROPOSAL_FILE, RefineAgentOutput)
    read_out = _read_typed(folders, folders.work, REFINE_READ_FILE, RefineReadOutput)
    judged = judge_fn(prepared, proposal, read_out)
    if judged.item != prepared.item:
        raise PhaseOutputError(
            f"Refine judge output item {judged.item} does not match input item {prepared.item}"
        )
    if not folders.out.exists():
        folders.make_out()
    write_json(folders.out / REFINE_JUDGE_FILE, judged)
    return judged


def validate_publish_writes(
    state: RefineState,
    judged: RefineJudgeOutput,
    *,
    expected_item: int,
) -> tuple[RefineWriteOp, ...]:
    """Validate that `judged` targets `expected_item` and uses only declared, capped write kinds."""
    if state.item != expected_item or judged.item != expected_item:
        raise PhaseOutputError(
            f"Refine publish refused result for item {judged.item}; expected item {expected_item}"
        )
    if len(judged.writes) > state.max_writes:
        raise PhaseOutputError(
            f"Refine publish refused {len(judged.writes)} writes; max is {state.max_writes}"
        )
    allowed = set(state.declared_writes)
    for op in judged.writes:
        if op.item != expected_item:
            raise PhaseOutputError(
                f"Refine publish refused write for item {op.item}; expected item {expected_item}"
            )
        if op.kind not in allowed:
            raise PhaseOutputError(
                f"Refine publish refused undeclared write kind {op.kind.value!r}"
            )
    return judged.writes


def run_publish_phase(
    folders: RunFolders,
    *,
    item: int,
    apply_op_fn: Callable[[RefineWriteOp], None] | None = None,
    dry_run: bool = False,
) -> RefinePublishResult:
    """Run `publish`: validate typed files and apply only declared capped writes for `item`."""
    state = _read_typed(folders, folders.state, REFINE_STATE_FILE, RefineState)
    _read_typed(folders, folders.out, REFINE_PROPOSAL_FILE, RefineAgentOutput)
    _read_typed(folders, folders.work, REFINE_READ_FILE, RefineReadOutput)
    judged = _read_typed(folders, folders.out, REFINE_JUDGE_FILE, RefineJudgeOutput)
    ops = validate_publish_writes(state, judged, expected_item=item)
    if not dry_run and apply_op_fn is not None:
        for op in ops:
            apply_op_fn(op)
    return RefinePublishResult(item=item, applied=ops, dry_run=dry_run)


def run_refine_phases(
    folders: RunFolders,
    *,
    repo: str,
    item: int,
    read_context: Callable[[], tuple[RefinePrepareInput, str]],
    propose_fn: Callable[[RefinePrepareInput], RefineAgentOutput],
    read_deps_fn: Callable[[RefineState, RefineAgentOutput], RefineReadOutput],
    judge_fn: Callable[
        [RefinePrepareInput, RefineAgentOutput, RefineReadOutput], RefineJudgeOutput
    ],
    apply_op_fn: Callable[[RefineWriteOp], None] | None = None,
    declared_writes: Sequence[RefineWriteKind] = DEFAULT_REFINE_WRITES,
    max_writes: int = 8,
    dry_run: bool = False,
) -> RefinePublishResult:
    """Execute all five refine phases in order: `prepare`, `agent`, `read`, `judge`, `publish`."""
    run_prepare_phase(
        folders,
        repo=repo,
        item=item,
        read_context=read_context,
        declared_writes=declared_writes,
        max_writes=max_writes,
    )
    run_agent_phase(folders, propose_fn=propose_fn)
    run_read_phase(folders, read_deps_fn=read_deps_fn)
    run_judge_phase(folders, judge_fn=judge_fn)
    return run_publish_phase(folders, item=item, apply_op_fn=apply_op_fn, dry_run=dry_run)


__all__ = [
    "DEFAULT_REFINE_WRITES",
    "REFINE_INPUT_FILE",
    "REFINE_JUDGE_FILE",
    "REFINE_PROPOSAL_FILE",
    "REFINE_READ_FILE",
    "REFINE_STATE_FILE",
    "RefineAgentOutput",
    "RefineJudgeOutput",
    "RefinePhase",
    "RefinePrepareInput",
    "RefinePublishResult",
    "RefineReadOutput",
    "RefineState",
    "RefineWriteKind",
    "RefineWriteOp",
    "run_agent_phase",
    "run_judge_phase",
    "run_prepare_phase",
    "run_publish_phase",
    "run_read_phase",
    "run_refine_phases",
    "serialize_refined_item",
    "validate_publish_writes",
]
