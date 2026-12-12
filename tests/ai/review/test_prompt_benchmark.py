"""Tests for the group-analysis four-arm prompt benchmark (#5820)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from devops_cli.ai.review.prompt_benchmark import (
    ARM_RUNS,
    ARMS,
    ArmScore,
    FloorRange,
    compute_aa_floor,
    decide_arm,
    evaluate_arms_with_pydantic_evals,
    render_benchmark_report,
    score_arm_sessions,
    score_session_dir,
)


def _write_session(
    session_dir: Path,
    *,
    findings: list[dict[str, object]],
    groups: list[dict[str, object]],
    group_analysis_prompt_tokens: int,
) -> Path:
    session_dir.mkdir(parents=True, exist_ok=True)
    (session_dir / "findings.json").write_text(
        json.dumps({"findings": findings}),
        encoding="utf-8",
    )
    (session_dir / "analysis.json").write_text(
        json.dumps({"groups": groups}),
        encoding="utf-8",
    )
    (session_dir / "profile.json").write_text(
        json.dumps(
            {
                "session_id": session_dir.name,
                "target": "sample",
                "stages": [
                    {
                        "name": "group_analysis",
                        "wall_seconds": 1.0,
                        "llm_calls": len(groups),
                        "prompt_tokens": group_analysis_prompt_tokens,
                        "completion_tokens": 100,
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    return session_dir


def test_the_four_arms_each_run_three_times() -> None:
    """The benchmark names four arms in order and each arm runs k = 3 reviews (#5820)."""
    assert (ARMS, ARM_RUNS) == (("baseline", "A/A", "G", "L"), 3)


def test_the_accept_rate_counts_each_producer_of_a_group(tmp_path: Path) -> None:
    """Each dispatched group counts once per producer; skipped groups are left out (#5820)."""
    session = _write_session(
        tmp_path / "session-1",
        findings=[
            {"fingerprint": "f-mypy", "producer": "mypy"},
            {"fingerprint": "f-semgrep", "producer": "semgrep"},
            {"fingerprint": "f-skip", "producer": "ruff"},
        ],
        groups=[
            {"group_id": "g1", "status": "verified", "finding_ids": ["f-mypy"]},
            {"group_id": "g2", "status": "rejected", "finding_ids": ["f-semgrep"]},
            {"group_id": "g3", "status": "skipped", "finding_ids": ["f-skip"]},
        ],
        group_analysis_prompt_tokens=400,
    )
    score = score_session_dir(session)
    assert score.producer_rates["mypy"] == pytest.approx(1.0)
    assert score.producer_rates["semgrep"] == pytest.approx(0.0)
    assert "ruff" not in score.producer_rates
    assert score.verified_groups == 1


def test_mixed_producer_group_counts_for_each_present_producer(tmp_path: Path) -> None:
    """A group holding findings from two producers counts once for each producer (#5820)."""
    session = _write_session(
        tmp_path / "session-mix",
        findings=[
            {"fingerprint": "f1", "producer": "mypy"},
            {"fingerprint": "f2", "producer": "semgrep"},
            {"fingerprint": "f3", "producer": "semgrep"},
        ],
        groups=[
            {"group_id": "g1", "status": "verified", "finding_ids": ["f1", "f2"]},
            {"group_id": "g2", "status": "rejected", "finding_ids": ["f3"]},
        ],
        group_analysis_prompt_tokens=500,
    )
    score = score_session_dir(session)
    assert score.producer_rates["mypy"] == pytest.approx(1.0)
    assert score.producer_rates["semgrep"] == pytest.approx(0.5)


def test_the_floor_is_the_aa_range() -> None:
    """The A/A floor is [min, max] across A/A runs; a candidate must beat max to pass (#5820)."""
    aa_floor = compute_aa_floor(
        [
            {"mypy": 0.40, "semgrep": 0.20},
            {"mypy": 0.50, "semgrep": 0.30},
            {"mypy": 0.60, "semgrep": 0.40},
        ]
    )
    assert aa_floor["mypy"] == FloorRange(low=0.40, high=0.60)
    assert aa_floor["mypy"].above_floor(0.70) is True
    assert aa_floor["mypy"].above_floor(0.60) is False


def test_the_decision_keeps_an_arm_that_passes_every_gate() -> None:
    """Keep an arm when mypy and semgrep beat the A/A floor, no producer drops, and tokens <= +10%."""
    aa_floor = {
        "mypy": FloorRange(low=0.40, high=0.60),
        "semgrep": FloorRange(low=0.30, high=0.50),
        "ruff": FloorRange(low=0.70, high=0.80),
    }
    baseline = ArmScore(
        arm="baseline",
        runs=3,
        producer_rates={"mypy": 0.50, "semgrep": 0.40, "ruff": 0.75},
        prompt_tokens=1000,
        verified_groups=10,
        prompt_tokens_per_accepted_group=100.0,
    )
    candidate = ArmScore(
        arm="G",
        runs=3,
        producer_rates={"mypy": 0.75, "semgrep": 0.65, "ruff": 0.72},
        prompt_tokens=1050,
        verified_groups=10,
        prompt_tokens_per_accepted_group=105.0,
    )
    decision = decide_arm(candidate, baseline=baseline, aa_floor=aa_floor)
    assert decision.decision == "keep"
    assert decision.failed_gates == ()


def test_the_decision_deletes_an_arm_that_fails_one_gate() -> None:
    """Delete an arm when mypy equals the floor upper bound, a producer drops, or tokens > +10%."""
    aa_floor = {
        "mypy": FloorRange(low=0.40, high=0.60),
        "semgrep": FloorRange(low=0.30, high=0.50),
        "ruff": FloorRange(low=0.70, high=0.80),
    }
    baseline = ArmScore(
        arm="baseline",
        runs=3,
        producer_rates={"mypy": 0.50, "semgrep": 0.40, "ruff": 0.75},
        prompt_tokens=1000,
        verified_groups=10,
        prompt_tokens_per_accepted_group=100.0,
    )
    mypy_fail = ArmScore(
        arm="G",
        runs=3,
        producer_rates={"mypy": 0.60, "semgrep": 0.70, "ruff": 0.75},
        prompt_tokens=1020,
        verified_groups=10,
        prompt_tokens_per_accepted_group=102.0,
    )
    decision = decide_arm(mypy_fail, baseline=baseline, aa_floor=aa_floor)
    assert decision.decision == "delete"
    assert "mypy" in decision.failed_gates

    token_fail = ArmScore(
        arm="L",
        runs=3,
        producer_rates={"mypy": 0.80, "semgrep": 0.80, "ruff": 0.80},
        prompt_tokens=1150,
        verified_groups=10,
        prompt_tokens_per_accepted_group=115.0,
    )
    token_decision = decide_arm(token_fail, baseline=baseline, aa_floor=aa_floor)
    assert token_decision.decision == "delete"
    assert "prompt_tokens" in token_decision.failed_gates

    drop_fail = ArmScore(
        arm="G",
        runs=3,
        producer_rates={"mypy": 0.80, "semgrep": 0.80, "ruff": 0.65},
        prompt_tokens=1000,
        verified_groups=10,
        prompt_tokens_per_accepted_group=100.0,
    )
    drop_decision = decide_arm(drop_fail, baseline=baseline, aa_floor=aa_floor)
    assert drop_decision.decision == "delete"
    assert any("ruff" in gate for gate in drop_decision.failed_gates)


def test_the_prompt_tokens_per_accepted_group(tmp_path: Path) -> None:
    """Prompt tokens per accepted group divides summed group_analysis prompt tokens by verified count."""
    s1 = _write_session(
        tmp_path / "s1",
        findings=[{"fingerprint": "f1", "producer": "mypy"}],
        groups=[{"group_id": "g1", "status": "verified", "finding_ids": ["f1"]}],
        group_analysis_prompt_tokens=300,
    )
    s2 = _write_session(
        tmp_path / "s2",
        findings=[
            {"fingerprint": "f2", "producer": "mypy"},
            {"fingerprint": "f3", "producer": "semgrep"},
        ],
        groups=[
            {"group_id": "g2", "status": "verified", "finding_ids": ["f2"]},
            {"group_id": "g3", "status": "verified", "finding_ids": ["f3"]},
        ],
        group_analysis_prompt_tokens=600,
    )
    arm_score = score_arm_sessions("G", [s1, s2])
    assert arm_score.prompt_tokens_per_accepted_group == pytest.approx(300.0)


def test_the_report_holds_each_result_column() -> None:
    """Rendered benchmark report holds one row per arm and every required column (#5820)."""
    aa_floor = {
        "mypy": FloorRange(low=0.40, high=0.60),
        "semgrep": FloorRange(low=0.30, high=0.50),
    }
    scores = [
        ArmScore(
            arm="baseline",
            runs=3,
            producer_rates={"mypy": 0.50, "semgrep": 0.40},
            prompt_tokens=900,
            verified_groups=3,
            prompt_tokens_per_accepted_group=300.0,
        ),
        ArmScore(
            arm="A/A",
            runs=3,
            producer_rates={"mypy": 0.50, "semgrep": 0.40},
            prompt_tokens=900,
            verified_groups=3,
            prompt_tokens_per_accepted_group=300.0,
        ),
        ArmScore(
            arm="G",
            runs=3,
            producer_rates={"mypy": 0.75, "semgrep": 0.65},
            prompt_tokens=930,
            verified_groups=3,
            prompt_tokens_per_accepted_group=310.0,
        ),
        ArmScore(
            arm="L",
            runs=3,
            producer_rates={"mypy": 0.50, "semgrep": 0.40},
            prompt_tokens=1050,
            verified_groups=3,
            prompt_tokens_per_accepted_group=350.0,
        ),
    ]
    decisions = evaluate_arms_with_pydantic_evals(scores, aa_floor=aa_floor)
    assert decisions["G"].decision == "keep"
    assert decisions["L"].decision == "delete"

    report = render_benchmark_report(scores, aa_floor=aa_floor, decisions=decisions)
    header = report.splitlines()[0]
    for col in (
        "Arm",
        "A/A floor",
        "mypy rate",
        "semgrep rate",
        "Prompt tokens / accepted group",
        "Decision",
    ):
        assert col in header
    for arm_name in ("baseline", "A/A", "G", "L"):
        assert f"| {arm_name} |" in report
