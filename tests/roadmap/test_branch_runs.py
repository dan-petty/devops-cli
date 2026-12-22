"""Tests for parallel branch runs and judge orchestration (#5533, ADR 0049, AW-J5)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from devops_cli.config.settings import (
    RoadmapImplementConfig,
    RoadmapRefineConfig,
    RoadmapStageConfig,
    load_settings,
)
from devops_cli.exceptions.validation import ValidationError as DevOpsValidationError
from devops_cli.roadmap.branch_runs import (
    AGENT_SEMAPHORE_NAME,
    BranchRunEntry,
    BranchRunResult,
    branch_cleanup_plan,
    branch_run_name,
    effective_branch_count,
    group_grades_by_branch_runs,
    is_branch_run_branch,
    judge_branch_runs,
    plan_branch_run_workflow,
    reclaim_stale_branch_runs,
    resume_branch_for,
)

PLAIN = "feat/123-example"


def test_branch_runs_setting_defaults_and_bounds() -> None:
    cfg = load_settings().roadmap
    assert cfg.stage.branch_runs == 1
    assert cfg.implement.branch_runs == 1
    assert cfg.refine.branch_runs == 1

    for cls in (RoadmapStageConfig, RoadmapImplementConfig, RoadmapRefineConfig):
        with pytest.raises(ValidationError, match="branch_runs"):
            cls(branch_runs=0)
        with pytest.raises(ValidationError, match="branch_runs"):
            cls(branch_runs=5)
        assert cls(branch_runs=4).branch_runs == 4


def test_default_single_branch_run_and_parallel_fan_out_plan() -> None:
    one = plan_branch_run_workflow(PLAIN, job="implement", item=123, branch_runs=1, dry_run=True)
    assert one["branch"] == PLAIN
    assert one["judge"] is None
    assert one["requests"] == 0
    assert one["steps"] == [{"name": "implement", "branch": PLAIN}]

    two = plan_branch_run_workflow(
        PLAIN,
        job="implement",
        item=123,
        branch_runs=2,
        workflow_name="implement-123",
        started_at="2026-12-22T00:00:00Z",
        deadline_at="2026-12-22T02:00:00Z",
        dry_run=True,
    )
    assert two["requests"] == 0
    assert two["checkout"]["workflow_name"] == "implement-123"
    assert [s["branch"] for s in two["parallel"]] == [f"{PLAIN}-1", f"{PLAIN}-2"]
    assert all(s["semaphore"] == AGENT_SEMAPHORE_NAME for s in two["parallel"])
    assert all(s["continueOn"] == {"failed": True} for s in two["parallel"])
    assert two["judge"]["after"] == ["implement-1", "implement-2"]

    three = plan_branch_run_workflow(PLAIN, job="stage", item=123, branch_runs=3)
    assert len(three["parallel"]) == 3
    assert all(s["semaphore"] == AGENT_SEMAPHORE_NAME for s in three["parallel"])

    with pytest.raises(DevOpsValidationError, match="between 1 and 4"):
        plan_branch_run_workflow(PLAIN, job="stage", item=123, branch_runs=0)


def test_branch_form_and_no_adoption_of_branch_run_branch() -> None:
    assert branch_run_name(PLAIN, 1) == f"{PLAIN}-1"
    assert is_branch_run_branch(f"{PLAIN}-2", PLAIN) is True
    assert is_branch_run_branch(PLAIN, PLAIN) is False
    with pytest.raises(DevOpsValidationError, match=r"outside 1\.\.4"):
        branch_run_name(PLAIN, 5)

    # Plain branch absent, suffixed branch exists: never adopt suffixed as plain.
    existing = {f"{PLAIN}-1"}
    plain_target, plain_base = resume_branch_for(
        PLAIN, None, existing_branches=existing, default_branch="main"
    )
    assert (plain_target, plain_base) == (PLAIN, "main")

    # Branch run 1 resumes its own branch; branch run 2 starts from default.
    assert resume_branch_for(PLAIN, 1, existing_branches=existing, default_branch="main") == (
        f"{PLAIN}-1",
        f"{PLAIN}-1",
    )
    assert resume_branch_for(PLAIN, 2, existing_branches=existing, default_branch="main") == (
        f"{PLAIN}-2",
        "main",
    )


def test_stale_branch_run_reclaim() -> None:
    entries = [
        BranchRunEntry(1, f"{PLAIN}-1", "pod-1", "t0", "t1", result="ok"),
        BranchRunEntry(2, f"{PLAIN}-2", "pod-2", "t0", "t1"),
        BranchRunEntry(3, f"{PLAIN}-3", "pod-3", "t0", "t1"),
    ]
    kept, reclaimed = reclaim_stale_branch_runs(entries, pod_states={"pod-3": "evicted"})
    assert [e.run_index for e in kept] == [1]
    assert reclaimed == [(2, "gone"), (3, "evicted")]


def test_judge_checks_first_joins_parts_handles_empty_and_sums_cost() -> None:
    # Failing run never sent to compare_fn.
    seen: list[list[int]] = []

    def spy_compare(
        pool: list[BranchRunResult] | tuple[BranchRunResult, ...],
    ) -> tuple[tuple[int, ...], str, dict[str, str]]:
        seen.append([r.run_index for r in pool])
        return (1, 2), "joined both", {"a": "1", "b": "2"}

    # One fails, one passes -> no model call, only passing used.
    one_pass = judge_branch_runs(
        [
            BranchRunResult(1, f"{PLAIN}-1", passed_checks=False, tokens=100, cost_usd_micros=10),
            BranchRunResult(2, f"{PLAIN}-2", passed_checks=True, tokens=200, cost_usd_micros=20),
        ],
        plain_branch=PLAIN,
        branch_runs=2,
        judge_tokens=50,
        judge_cost_usd_micros=5,
    )
    assert one_pass.result == "ok"
    assert one_pass.push_branch == PLAIN
    assert one_pass.used_runs == (2,)
    assert one_pass.unused_runs == (1,)
    assert one_pass.tokens == 350
    assert one_pass.cost_usd_micros == 35
    assert one_pass.model_called is False

    # Partial checks joined with compare_fn.
    joined = judge_branch_runs(
        [
            BranchRunResult(
                1,
                f"{PLAIN}-1",
                passed_checks=False,
                checks_passed=("c1",),
                parts={"a": "1"},
                tokens=10,
                cost_usd_micros=1,
            ),
            BranchRunResult(
                2,
                f"{PLAIN}-2",
                passed_checks=False,
                checks_passed=("c2",),
                parts={"b": "2"},
                tokens=20,
                cost_usd_micros=2,
            ),
            BranchRunResult(
                3, f"{PLAIN}-3", passed_checks=False, checks_passed=(), tokens=30, cost_usd_micros=3
            ),
        ],
        plain_branch=PLAIN,
        branch_runs=3,
        compare_fn=spy_compare,
        judge_tokens=40,
        judge_cost_usd_micros=4,
    )
    assert seen == [[1, 2]]
    assert joined.used_runs == (1, 2)
    assert joined.unused_runs == (3,)
    assert joined.joined_parts == {"a": "1", "b": "2"}
    assert joined.tokens == 100
    assert joined.cost_usd_micros == 10
    assert joined.model_called is True

    # Zero usable runs -> failed, push nothing.
    none_ok = judge_branch_runs(
        [BranchRunResult(1, f"{PLAIN}-1", passed_checks=False, tokens=5, cost_usd_micros=1)],
        plain_branch=PLAIN,
        branch_runs=1,
    )
    assert none_ok.result == "failed"
    assert none_ok.push_branch is None
    assert none_ok.used_runs == ()


def test_cleanup_and_grade_grouping() -> None:
    branches = [PLAIN, f"{PLAIN}-1", f"{PLAIN}-2", "docs/other"]
    keep_during, del_during = branch_cleanup_plan(PLAIN, branches, judge_running=True)
    assert del_during == []
    assert set(keep_during) == set(branches)
    assert effective_branch_count(PLAIN, branches, judge_running=True) == 2

    keep_after, del_after = branch_cleanup_plan(PLAIN, branches, judge_running=False)
    assert keep_after == [PLAIN, "docs/other"]
    assert del_after == [f"{PLAIN}-1", f"{PLAIN}-2"]
    assert effective_branch_count(PLAIN, branches, judge_running=False) == 4

    groups = group_grades_by_branch_runs(
        [
            {"branch_runs": 1, "success": True, "tokens": 100, "cost_usd_micros": 10},
            {"branch_runs": 1, "success": False, "tokens": 100, "cost_usd_micros": 10},
            {"branch_runs": 2, "success": True, "tokens": 300, "cost_usd_micros": 30},
        ]
    )
    assert [
        (g.branch_runs, g.total, g.succeeded, g.success_rate, g.tokens_per_success) for g in groups
    ] == [
        (1, 2, 1, 0.5, 200.0),
        (2, 1, 1, 1.0, 300.0),
    ]
