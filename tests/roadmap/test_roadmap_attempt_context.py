"""Tests for the attempt context tracking efficiency metrics and first-pass rules (#5168)."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import pytest

from devops_cli import __version__
from devops_cli.roadmap.job_result import AttemptContext
from tests.support.roadmap_job_result import result_lines

if TYPE_CHECKING:
    pass


def test_first_pass_table_and_boundary_values() -> None:
    """Verify that FIRST_PASS is defined and covers all 8 roadmap jobs at boundary values."""
    from devops_cli.roadmap import job_result

    assert hasattr(job_result, "FIRST_PASS"), "job_result must define FIRST_PASS table"
    first_pass_table = getattr(job_result, "FIRST_PASS")
    assert hasattr(job_result, "RoadmapJob")
    roadmap_job = job_result.RoadmapJob

    expected_jobs = {
        roadmap_job.STAGE,
        roadmap_job.IMPLEMENT,
        roadmap_job.REFINE,
        roadmap_job.REFINE_JUDGE,
        roadmap_job.ALTERNATIVES,
        roadmap_job.INTAKE,
    }
    assert hasattr(roadmap_job, "RETITLE"), "RoadmapJob must have RETITLE"
    expected_jobs.add(roadmap_job.FIX_CHECKS)
    expected_jobs.add(roadmap_job.FIX_CONFLICT)
    expected_jobs.add(roadmap_job.JEV)
    expected_jobs.add(roadmap_job.CODE_REVIEW)
    expected_jobs.add(roadmap_job.INFRA_APPLY)

    assert set(first_pass_table.keys()) == expected_jobs

    assert hasattr(job_result, "is_first_pass"), "job_result must define is_first_pass"
    is_fp = getattr(job_result, "is_first_pass")

    # 1. stage: staged, plan_calls <= 1
    assert (
        is_fp(roadmap_job.STAGE, "staged", {"plan_calls": 1, "returns": 0, "verify_rounds": 1})
        is True
    )
    assert (
        is_fp(roadmap_job.STAGE, "staged", {"plan_calls": 0, "returns": 0, "verify_rounds": 1})
        is True
    )
    assert (
        is_fp(roadmap_job.STAGE, "staged", {"plan_calls": 2, "returns": 0, "verify_rounds": 1})
        is False
    )
    assert is_fp(roadmap_job.STAGE, "staged", {"verify_rounds": 1}) is False  # missing plan_calls
    assert is_fp(roadmap_job.STAGE, "needs_split", {"plan_calls": 1}) is False

    # 2. implement: drafted with repair_rounds = 0 (dead extensions limit removed, #7077)
    assert is_fp(roadmap_job.IMPLEMENT, "drafted", {"repair_rounds": 0}) is True
    assert is_fp(roadmap_job.IMPLEMENT, "drafted", {"repair_rounds": 1}) is False
    assert is_fp(roadmap_job.IMPLEMENT, "stopped", {"repair_rounds": 0}) is False
    assert all(limit.count != "extensions" for limit in first_pass_table[roadmap_job.IMPLEMENT])

    # 4. refine: success with tries = 1
    assert is_fp(roadmap_job.REFINE, "ready", {"tries": 1}) is True
    assert is_fp(roadmap_job.REFINE, "person", {"tries": 1}) is True
    assert is_fp(roadmap_job.REFINE, "split", {"tries": 1}) is True
    assert is_fp(roadmap_job.REFINE, "blocked", {"tries": 1}) is True
    assert is_fp(roadmap_job.REFINE, "alternatives", {"tries": 1}) is True
    assert is_fp(roadmap_job.REFINE, "edit", {"tries": 1}) is True
    assert is_fp(roadmap_job.REFINE, "ready", {"tries": 2}) is False
    assert is_fp(roadmap_job.REFINE, "retry", {"tries": 1}) is False
    assert is_fp(roadmap_job.REFINE, "error", {"tries": 1}) is False

    # 5. refine_judge: approved with round = 1 and findings = 0
    assert is_fp(roadmap_job.REFINE_JUDGE, "approved", {"round": 1, "findings": 0}) is True
    assert is_fp(roadmap_job.REFINE_JUDGE, "approved", {"round": 2, "findings": 0}) is False
    assert is_fp(roadmap_job.REFINE_JUDGE, "approved", {"round": 1, "findings": 1}) is False
    assert is_fp(roadmap_job.REFINE_JUDGE, "refused", {"round": 1, "findings": 0}) is False

    # 6. alternatives: a verdict with returns = 0
    assert is_fp(roadmap_job.ALTERNATIVES, "covers", {"returns": 0}) is True
    assert is_fp(roadmap_job.ALTERNATIVES, "in-use", {"returns": 0}) is True
    assert is_fp(roadmap_job.ALTERNATIVES, "covers", {"returns": 1}) is False
    assert is_fp(roadmap_job.ALTERNATIVES, "failed", {"returns": 0}) is False

    # 7. intake: placed or duplicate with no model fallback (fallbacks = 0)
    assert is_fp(roadmap_job.INTAKE, "placed", {"fallbacks": 0}) is True
    assert is_fp(roadmap_job.INTAKE, "duplicate", {"fallbacks": 0}) is True
    assert is_fp(roadmap_job.INTAKE, "placed", {"fallbacks": 1}) is False
    assert is_fp(roadmap_job.INTAKE, "skipped", {"fallbacks": 0}) is False

    # 8. fix_checks and fix_conflict: judged by fix_checks_attempt / fix_conflict_attempt (#7077)
    assert is_fp(roadmap_job.FIX_CHECKS, "repaired", {"fix_checks_attempt": 1}) is True
    assert is_fp(roadmap_job.FIX_CHECKS, "ready", {"fix_checks_attempt": 1}) is True
    assert is_fp(roadmap_job.FIX_CHECKS, "repaired", {"fix_checks_attempt": 2}) is False
    assert (
        is_fp(roadmap_job.FIX_CHECKS, "repaired", {"attempt": 3, "fix_checks_attempt": 1}) is True
    )
    assert is_fp(roadmap_job.FIX_CHECKS, "planned", {"fix_checks_attempt": 1}) is False
    assert is_fp(roadmap_job.FIX_CONFLICT, "resolved", {"fix_conflict_attempt": 1}) is True
    assert is_fp(roadmap_job.FIX_CONFLICT, "no_conflict", {"fix_conflict_attempt": 1}) is True
    assert is_fp(roadmap_job.FIX_CONFLICT, "resolved", {"fix_conflict_attempt": 2}) is False
    assert (
        is_fp(roadmap_job.FIX_CONFLICT, "resolved", {"attempt": 3, "fix_conflict_attempt": 1})
        is True
    )

    # 9. infra_apply: applied with retries = 0 (#8500)
    assert is_fp(roadmap_job.INFRA_APPLY, "applied", {"retries": 0}) is True
    assert is_fp(roadmap_job.INFRA_APPLY, "applied", {"retries": 1}) is False
    assert is_fp(roadmap_job.INFRA_APPLY, "failed", {"retries": 0}) is False


def test_attempt_context_tallies_model_calls_tokens_cost_and_gh_requests() -> None:
    """Verify that AttemptContext records model calls, tokens, integer micro-dollars, and GH requests."""
    from devops_cli.roadmap import job_result

    assert hasattr(job_result, "attempt_context"), "job_result must define attempt_context"
    attempt_context = getattr(job_result, "attempt_context")

    assert hasattr(job_result, "record_attempt_ai")
    assert hasattr(job_result, "record_attempt_gh")
    record_ai = getattr(job_result, "record_attempt_ai")
    record_gh = getattr(job_result, "record_attempt_gh")

    with attempt_context() as ctx:
        # Before recording
        assert ctx.model_calls == 0
        assert ctx.tokens == 0
        assert ctx.cost_usd_micros == 0
        assert ctx.gh_requests == 0
        assert ctx.seconds >= 0

        # Record AI call: 150 tokens, $0.0025 -> 2500 micros
        record_ai(150, 0.0025)
        assert ctx.model_calls == 1
        assert ctx.tokens == 150
        assert ctx.cost_usd_micros == 2500

        # Record local model call: 50 tokens, $0.0 -> 0 micros added
        record_ai(50, 0.0)
        assert ctx.model_calls == 2
        assert ctx.tokens == 200
        assert ctx.cost_usd_micros == 2500

        # Record GitHub requests
        record_gh()
        record_gh()
        assert ctx.gh_requests == 2


def test_a_paused_tally_goes_on_in_a_process_with_another_clock(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The phases of the refine unit are processes, each with a monotonic clock of its own. The
    seconds and the counts of the last phase hold those of the earlier phases (#10265)."""
    from devops_cli.roadmap import job_result

    clock = 5000.0
    monkeypatch.setattr(job_result.time, "perf_counter", lambda: clock)
    with job_result.attempt_context() as first:
        clock += 40
        job_result.record_attempt_ai(150, 0.0025)
        given = first.paused()

    clock = 7.0
    with job_result.attempt_context(given) as second:
        clock += 2
        job_result.record_attempt_ai(50, 0.0)
        job_result.record_attempt_gh()

    assert (second.seconds, second.model_calls, second.tokens) == (42, 2, 200)
    assert (second.cost_usd_micros, second.gh_requests) == (2500, 1)


def test_log_job_result_in_attempt_context_emits_first_pass_and_efficiency_fields(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Verify that log_job_result outputs first_pass after infra, and includes context counts."""
    from devops_cli.roadmap import job_result

    assert hasattr(job_result, "attempt_context")
    attempt_context = getattr(job_result, "attempt_context")
    record_ai = getattr(job_result, "record_attempt_ai")
    record_gh = getattr(job_result, "record_attempt_gh")
    log_job_result = job_result.log_job_result
    roadmap_job = job_result.RoadmapJob

    with caplog.at_level(logging.INFO), attempt_context():
        record_ai(300, 0.005)  # 300 tokens, 5000 micros
        record_gh()
        log_job_result(
            roadmap_job.STAGE,
            "owner/repo",
            42,
            "staged",
            counts={"plan_calls": 1, "returns": 0, "verify_rounds": 1},
        )

    lines = result_lines(caplog)
    assert len(lines) == 1
    line = lines[0]

    # Verify first_pass position is immediately after infra=false
    assert " infra=false first_pass=true " in line
    assert "model_calls=1" in line
    assert "tokens=300" in line
    assert "cost_usd_micros=5000" in line
    assert "gh_requests=1" in line
    assert "seconds=" in line
    assert "plan_calls=1" in line
    assert "returns=0" in line
    assert "verify_rounds=1" in line
    assert f"version={__version__}" in line


def test_for_each_job_writes_attempt_with_efficiency_counts(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """For each job, verify that an attempt in context logs first_pass, model_calls, tokens, seconds, cost_usd_micros, and gh_requests."""
    from devops_cli.roadmap import job_result

    assert hasattr(job_result, "attempt_context")
    attempt_context = getattr(job_result, "attempt_context")
    record_ai = getattr(job_result, "record_attempt_ai")
    record_gh = getattr(job_result, "record_attempt_gh")
    log_job_result = job_result.log_job_result
    roadmap_job = job_result.RoadmapJob

    jobs = [
        (
            roadmap_job.STAGE,
            "staged",
            {"plan_calls": 1, "returns": 0, "verify_rounds": 1},
        ),
        (roadmap_job.IMPLEMENT, "drafted", {"repair_rounds": 0}),
        (roadmap_job.REFINE, "ready", {"tries": 1}),
        (roadmap_job.REFINE_JUDGE, "approved", {"round": 1, "findings": 0}),
        (roadmap_job.ALTERNATIVES, "covers", {"returns": 0}),
        (roadmap_job.INTAKE, "placed", {"fallbacks": 0}),
    ]

    with caplog.at_level(logging.INFO):
        for job, result, extra_counts in jobs:
            with attempt_context():
                record_ai(100, 0.001)
                record_gh()
                log_job_result(job, "owner/repo", 1, result, counts=extra_counts)

    lines = result_lines(caplog)
    assert len(lines) == len(jobs)
    for line in lines:
        assert "first_pass=true" in line
        assert "model_calls=1" in line
        assert "tokens=100" in line
        assert "cost_usd_micros=1000" in line
        assert "gh_requests=1" in line
        assert "seconds=" in line


def test_model_call_in_job_pod_adds_to_counters_with_row_label(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A model call in a Job pod adds to the counters with the row label of its job (#5168)."""
    from devops_cli.ai.spend.ledger import track_request_spend
    from devops_cli.github.request_scope import request_scope

    emitted_records: list[tuple[object, object, dict[str, str]]] = []

    import devops_cli.telemetry.instruments as inst

    monkeypatch.setattr(
        inst,
        "emit",
        lambda instrument, value, labels: emitted_records.append((instrument, value, labels)),
    )

    for job_row in ("stage", "retitle", "implement"):
        emitted_records.clear()
        with request_scope(repo="owner/repo", row=job_row):
            track_request_spend(
                provider="openai",
                model="gpt-4o",
                server="https://api.openai.com",
                prompt_tokens=10,
                completion_tokens=5,
                cached=False,
            )

        rows = [labels.get("row") for _, _, labels in emitted_records]
        assert len(rows) > 0
        assert all(row == job_row for row in rows)


def test_the_tally_of_an_attempt_joins_the_tallies_of_runs_at_the_same_time() -> None:
    """The counts add up, `seconds` counts the longest run, and the result shares nothing with a
    run that still works (#11390)."""
    base = AttemptContext(start_time=-10.0, gh_requests=3)
    first = AttemptContext(start_time=-40.0)
    first.record_model(100, 0.25, model="a", route="r/a", input_tokens=60)
    first.record_tool("read", error_class="timeout")
    second = AttemptContext(start_time=-90.0)
    second.record_trial("trial-1", model="b", current_band="low")
    for tokens in (200, 300):
        second.record_model(tokens, 0.5, model="b", route="r/b", input_tokens=tokens)
    second.record_tool("read", error_class="timeout")
    second.record_tool("read", error_class="denied")

    joined = base.joined(first, second)

    second.record_model(999, 9.0, model="c", input_tokens=999)
    second.record_tool("grep", error_class="timeout")
    assert joined.start_time == -100.0
    counts = joined.shifted(100.0).counts()
    assert {key: counts[key] for key in counts if key != "seconds"} == {
        "model_calls": 3,
        "tokens": 600,
        "cost_usd_micros": 1_250_000,
        "gh_requests": 3,
        "tool_calls": 3,
        "tool_errors": 3,
        "models": 2,
        "input_tokens_p50": 200,
        "input_tokens_max": 300,
    }
    assert joined.names() == {
        "tool_error_top": "read",
        "tool_error_class": "timeout",
        "model": "b",
        "route": "r/b",
        "trial": "trial-1",
        "current_band": "low",
    }
    assert base.joined() == base
