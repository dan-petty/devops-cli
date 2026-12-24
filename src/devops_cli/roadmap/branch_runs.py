"""Parallel branch runs and judge orchestration for roadmap jobs (#5533, ADR 0049, AW-J5).

When `roadmap.<job>.branch_runs` is 1 (the default), a job runs one unit on the plain branch
`<type>/<issue>-<slug>` with no suffix and no judge. When `branch_runs` is 2..4, the sweep plans
one Argo Workflow with N parallel branch-run pods on `<branch>-<i>` (each holding a slot of the
`agent` semaphore) followed by a `judge` step that runs checks first and calls a model only to
compare usable branch runs.

No row submits this plan yet. `agent` is the lane of the stage Workflows and has 1 slot, and the
implement Workflows have the lane `implement` (#11248). So N runs in the lane `agent` run one after
the other, and a row that submits the plan needs a lane of its own.
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Final

from devops_cli.config.constants import CONST_ROADMAP_LIMIT_CEILING_FACTOR
from devops_cli.exceptions.validation import ValidationError

AGENT_SEMAPHORE_NAME: Final[str] = "agent"
STALE_POD_CLASSES: Final[frozenset[str]] = frozenset({"evicted", "deadline", "failed", "gone"})


def branch_run_name(plain_branch: str, index: int) -> str:
    """Return `<plain_branch>-<index>` for 1-based branch-run `index`."""
    if index < 1 or index > CONST_ROADMAP_LIMIT_CEILING_FACTOR:
        raise ValidationError(
            f"branch run index {index} outside 1..{CONST_ROADMAP_LIMIT_CEILING_FACTOR}"
        )
    return f"{plain_branch}-{index}"


def is_branch_run_branch(branch: str, plain_branch: str) -> bool:
    """Return True when `branch` is `<plain_branch>-<n>` for a positive integer `n`."""
    return bool(re.fullmatch(rf"{re.escape(plain_branch)}-[1-9][0-9]*", branch))


def resume_branch_for(
    plain_branch: str,
    run_index: int | None,
    *,
    existing_branches: set[str],
    default_branch: str = "main",
) -> tuple[str, str]:
    """Return `(target_branch, base_branch)` without ever adopting a branch-run branch as plain."""
    if run_index is None:
        base = plain_branch if plain_branch in existing_branches else default_branch
        return plain_branch, base
    target = branch_run_name(plain_branch, run_index)
    if target in existing_branches:
        return target, target
    base = plain_branch if plain_branch in existing_branches else default_branch
    return target, base


@dataclass(frozen=True)
class BranchRunEntry:
    """Check-out entry written by one branch-run pod before work and updated at check-in."""

    run_index: int
    branch: str
    pod_name: str
    started_at: str
    deadline_at: str
    result: str | None = None
    reclaim_class: str | None = None

    @property
    def checked_in(self) -> bool:
        return self.result is not None


@dataclass(frozen=True)
class WorkflowCheckout:
    """Top-level check-out entry for a multi-branch-run Workflow."""

    job: str
    workflow_name: str
    started_at: str
    deadline_at: str
    checked_in: bool = False


@dataclass(frozen=True)
class BranchRunResult:
    """Result and cost record of one branch-run step."""

    run_index: int
    branch: str
    passed_checks: bool
    checks_passed: tuple[str, ...] = ()
    tokens: int = 0
    cost_usd_micros: int = 0
    result: str = "ok"
    summary: str = ""
    parts: Mapping[str, str] = field(default_factory=dict)

    def result_line_fields(self, *, branch_runs: int) -> dict[str, Any]:
        return {
            "branch_runs": branch_runs,
            "run_index": self.run_index,
            "branch": self.branch,
            "result": self.result,
            "tokens": self.tokens,
            "cost_usd_micros": self.cost_usd_micros,
        }


@dataclass(frozen=True)
class JudgeDecision:
    """Outcome of the judge step after all branch runs end or reach their deadline."""

    result: str
    branch_runs: int
    push_branch: str | None
    used_runs: tuple[int, ...]
    unused_runs: tuple[int, ...]
    reason: str
    joined_parts: Mapping[str, str] = field(default_factory=dict)
    tokens: int = 0
    cost_usd_micros: int = 0
    model_called: bool = False

    def result_line_fields(self) -> dict[str, Any]:
        return {
            "branch_runs": self.branch_runs,
            "result": self.result,
            "push_branch": self.push_branch,
            "used_runs": list(self.used_runs),
            "unused_runs": list(self.unused_runs),
            "reason": self.reason,
            "tokens": self.tokens,
            "cost_usd_micros": self.cost_usd_micros,
        }


@dataclass(frozen=True)
class BranchRunGradeGroup:
    """Grade summary grouped by `branch_runs` for `devops roadmap eval grades`."""

    branch_runs: int
    total: int
    succeeded: int
    success_rate: float
    tokens_per_success: float
    cost_usd_micros_per_success: float


def plan_branch_run_workflow(
    plain_branch: str,
    *,
    job: str,
    item: int,
    branch_runs: int,
    workflow_name: str = "",
    started_at: str = "",
    deadline_at: str = "",
    default_branch: str = "main",
    dry_run: bool = False,
) -> dict[str, Any]:
    """Plan a single-unit run (`branch_runs=1`) or a parallel fan-out + judge Workflow (`2..4`)."""
    if branch_runs < 1 or branch_runs > CONST_ROADMAP_LIMIT_CEILING_FACTOR:
        raise ValidationError(
            f"branch_runs must be between 1 and {CONST_ROADMAP_LIMIT_CEILING_FACTOR}, got {branch_runs}"
        )
    if branch_runs == 1:
        return {
            "job": job,
            "item": item,
            "branch_runs": 1,
            "branch": plain_branch,
            "default_branch": default_branch,
            "dry_run": dry_run,
            "requests": 0,
            "steps": [{"name": job, "branch": plain_branch}],
            "judge": None,
        }
    name = workflow_name or f"{job}-{item}"
    parallel_steps = [
        {
            "name": f"{job}-{i}",
            "run_index": i,
            "branch": branch_run_name(plain_branch, i),
            "semaphore": AGENT_SEMAPHORE_NAME,
            "continueOn": {"failed": True},
        }
        for i in range(1, branch_runs + 1)
    ]
    return {
        "job": job,
        "item": item,
        "branch_runs": branch_runs,
        "branch": plain_branch,
        "default_branch": default_branch,
        "dry_run": dry_run,
        "requests": 0,
        "checkout": {
            "job": job,
            "workflow_name": name,
            "started_at": started_at,
            "deadline_at": deadline_at,
        },
        "parallel": parallel_steps,
        "judge": {
            "name": "judge",
            "after": [step["name"] for step in parallel_steps],
            "continueOn": {"failed": True},
        },
    }


def reclaim_stale_branch_runs(
    entries: Sequence[BranchRunEntry],
    *,
    pod_states: Mapping[str, str],
) -> tuple[list[BranchRunEntry], list[tuple[int, str]]]:
    """Free entries for missing, evicted, late, or failed branch-run pods."""
    kept: list[BranchRunEntry] = []
    reclaimed: list[tuple[int, str]] = []
    for entry in entries:
        if entry.checked_in:
            kept.append(entry)
            continue
        state = pod_states.get(entry.pod_name, "gone")
        if state in STALE_POD_CLASSES:
            reclaimed.append((entry.run_index, state))
        else:
            kept.append(entry)
    return kept, reclaimed


def judge_branch_runs(
    results: Sequence[BranchRunResult],
    *,
    plain_branch: str,
    branch_runs: int,
    compare_fn: Callable[[Sequence[BranchRunResult]], tuple[tuple[int, ...], str, dict[str, str]]]
    | None = None,
    judge_tokens: int = 0,
    judge_cost_usd_micros: int = 0,
) -> JudgeDecision:
    """Run deterministic checks first, compare usable branch runs via `compare_fn`, and sum cost."""
    total_tokens = sum(r.tokens for r in results) + judge_tokens
    total_cost = sum(r.cost_usd_micros for r in results) + judge_cost_usd_micros

    usable = [r for r in results if r.passed_checks or r.checks_passed]
    usable_ids = {r.run_index for r in usable}
    unused = tuple(r.run_index for r in results if r.run_index not in usable_ids)

    if not usable:
        return JudgeDecision(
            result="failed",
            branch_runs=branch_runs,
            push_branch=None,
            used_runs=(),
            unused_runs=unused,
            reason="no usable branch run",
            tokens=total_tokens,
            cost_usd_micros=total_cost,
            model_called=False,
        )

    full_pass = [r for r in usable if r.passed_checks]
    pool = full_pass if full_pass else usable

    if len(pool) == 1 and compare_fn is None:
        chosen = pool[0]
        return JudgeDecision(
            result="ok",
            branch_runs=branch_runs,
            push_branch=plain_branch,
            used_runs=(chosen.run_index,),
            unused_runs=tuple(r.run_index for r in results if r.run_index != chosen.run_index),
            reason="only usable branch run passed checks",
            joined_parts=dict(chosen.parts),
            tokens=total_tokens,
            cost_usd_micros=total_cost,
            model_called=False,
        )

    if compare_fn is not None:
        used, reason, joined = compare_fn(pool)
        used_set = set(used)
        return JudgeDecision(
            result="ok",
            branch_runs=branch_runs,
            push_branch=plain_branch,
            used_runs=tuple(used),
            unused_runs=tuple(r.run_index for r in results if r.run_index not in used_set),
            reason=reason,
            joined_parts=dict(joined),
            tokens=total_tokens,
            cost_usd_micros=total_cost,
            model_called=True,
        )

    best = max(pool, key=lambda r: (r.passed_checks, len(r.checks_passed), -r.run_index))
    joined_parts: dict[str, str] = {}
    used_runs: list[int] = []
    if len(full_pass) == 0 and len(pool) > 1:
        for run in pool:
            if run.parts:
                used_runs.append(run.run_index)
                joined_parts.update(run.parts)
        return JudgeDecision(
            result="ok",
            branch_runs=branch_runs,
            push_branch=plain_branch,
            used_runs=tuple(used_runs) or (best.run_index,),
            unused_runs=tuple(r.run_index for r in results if r.run_index not in set(used_runs)),
            reason="joined partial checks",
            joined_parts=joined_parts,
            tokens=total_tokens,
            cost_usd_micros=total_cost,
            model_called=False,
        )
    return JudgeDecision(
        result="ok",
        branch_runs=branch_runs,
        push_branch=plain_branch,
        used_runs=(best.run_index,),
        unused_runs=tuple(r.run_index for r in results if r.run_index != best.run_index),
        reason="best branch run by checks",
        joined_parts=dict(best.parts),
        tokens=total_tokens,
        cost_usd_micros=total_cost,
        model_called=False,
    )


def branch_cleanup_plan(
    plain_branch: str,
    branches: Sequence[str],
    *,
    judge_running: bool,
) -> tuple[list[str], list[str]]:
    """Return `(keep, delete)` for branch-run cleanup relative to the judge step."""
    keep: list[str] = []
    delete: list[str] = []
    for branch in branches:
        if is_branch_run_branch(branch, plain_branch):
            if judge_running:
                keep.append(branch)
            else:
                delete.append(branch)
        else:
            keep.append(branch)
    return keep, delete


def effective_branch_count(
    plain_branch: str,
    branches: Sequence[str],
    *,
    judge_running: bool,
) -> int:
    """Count `plain_branch` and its `<plain>-<i>` siblings as one branch while the judge runs."""
    if not judge_running:
        return len(branches)
    seen_group = False
    count = 0
    for branch in branches:
        if branch == plain_branch or is_branch_run_branch(branch, plain_branch):
            if not seen_group:
                count += 1
                seen_group = True
        else:
            count += 1
    return count


def group_grades_by_branch_runs(
    rows: Sequence[Mapping[str, Any]],
) -> tuple[BranchRunGradeGroup, ...]:
    """Group job result lines by `branch_runs` with success rate and cost per success."""
    grouped: dict[int, list[Mapping[str, Any]]] = defaultdict(list)
    for row in rows:
        br = int(row.get("branch_runs", 1))
        grouped[br].append(row)
    summaries: list[BranchRunGradeGroup] = []
    for br in sorted(grouped):
        items = grouped[br]
        total = len(items)
        succeeded = sum(1 for item in items if item.get("success", item.get("result") == "ok"))
        tokens_sum = sum(int(item.get("tokens", 0)) for item in items)
        cost_sum = sum(int(item.get("cost_usd_micros", 0)) for item in items)
        denom = succeeded if succeeded > 0 else 1
        summaries.append(
            BranchRunGradeGroup(
                branch_runs=br,
                total=total,
                succeeded=succeeded,
                success_rate=(succeeded / total) if total else 0.0,
                tokens_per_success=tokens_sum / denom if succeeded else 0.0,
                cost_usd_micros_per_success=cost_sum / denom if succeeded else 0.0,
            )
        )
    return tuple(summaries)


__all__ = [
    "AGENT_SEMAPHORE_NAME",
    "STALE_POD_CLASSES",
    "BranchRunEntry",
    "BranchRunGradeGroup",
    "BranchRunResult",
    "JudgeDecision",
    "WorkflowCheckout",
    "branch_cleanup_plan",
    "branch_run_name",
    "effective_branch_count",
    "group_grades_by_branch_runs",
    "is_branch_run_branch",
    "judge_branch_runs",
    "plan_branch_run_workflow",
    "reclaim_stale_branch_runs",
    "resume_branch_for",
]
