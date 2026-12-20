"""Each roadmap job logs one result line for each attempt, with counts and fixed names only, so a
Loki query gives the success ratio of the job (#4845)."""

from __future__ import annotations

import json
import logging
from typing import Any

import pytest

from devops_cli import __version__
from devops_cli.roadmap.failure import FailureClass
from devops_cli.roadmap.intake.intake import CandidateResult
from devops_cli.roadmap.job_result import (
    SUCCESS_RESULTS,
    BrainDailyResult,
    CodeReviewResult,
    FindingStepResult,
    GradeCheckResult,
    InfraApplyResult,
    InfraPlanResult,
    JevResult,
    RoadmapJob,
    job_lines_to_stderr,
    log_job_result,
)
from devops_cli.roadmap.refine.refine import NextStep
from devops_cli.roadmap.stage.stage import StageResult
from devops_cli.roadmap.steps.fix_conflict import FixConflictResult
from devops_cli.roadmap.steps.review import ReviewResult
from devops_cli.roadmap.stores.store import FixChecksResult, ImplementResult, JudgeVerdict, Verdict
from tests.support.roadmap_job_result import result_fields, result_lines

RetitleResult: Any = None
try:
    from devops_cli.roadmap.retitle import RetitleResult as _RetitleResult

    RetitleResult = _RetitleResult
except ImportError:
    pass

ISSUE_TEXT = "The job drops the last comment of a thread"


def test_a_line_holds_the_job_the_item_the_result_its_class_and_counts_in_order(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.INFO):
        log_job_result(
            RoadmapJob.STAGE,
            "owner/repo",
            12,
            "failed",
            failure=FailureClass.PROVIDER,
            counts={"plan_calls": 2, "returns": 1, "tokens": 900},
        )

    assert result_lines(caplog) == [
        "roadmap job result: job=stage repo=owner/repo item=#12 result=failed success=false "
        f"class=provider infra=true first_pass=false effort=none plan_calls=2 returns=1 tokens=900 pipeline=1 unit=- version={__version__}"
    ]


def test_a_stage_line_with_engine_appends_engine_after_version(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Passing `engine=` appends `engine=<name>` after `version=` (#7269)."""
    with caplog.at_level(logging.INFO):
        log_job_result(
            RoadmapJob.STAGE,
            "owner/repo",
            12,
            "staged",
            counts={"plan_calls": 1, "tokens": 500, "seconds": 30},
            engine="kilo",
        )

    assert result_lines(caplog) == [
        "roadmap job result: job=stage repo=owner/repo item=#12 result=staged success=true "
        f"class=none infra=false first_pass=true effort=none plan_calls=1 tokens=500 seconds=30 pipeline=1 unit=- version={__version__} engine=kilo"
    ]


def test_a_spent_provider_key_is_an_infrastructure_cut_and_stays_out_of_the_grade(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.INFO):
        log_job_result(
            RoadmapJob.STAGE, "owner/repo", 5, "failed", failure=FailureClass.SPEND_LIMIT
        )
        log_job_result(
            RoadmapJob.IMPLEMENT, "owner/repo", 6, "stopped", failure=FailureClass.SPEND_LIMIT
        )

    assert [" class=spend_limit infra=true " in line for line in result_lines(caplog)] == [
        True,
        True,
    ]


def test_an_intended_result_with_no_failure_is_a_success_and_no_infrastructure_cut(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.INFO):
        log_job_result(RoadmapJob.IMPLEMENT, "owner/repo", 3, "drafted")
        log_job_result(RoadmapJob.IMPLEMENT, "owner/repo", 4, "stopped", failure=FailureClass.TEST)

    assert [line.split(" class=")[0].split(" result=")[1] for line in result_lines(caplog)] == [
        "drafted success=true",
        "stopped success=false",
    ]
    assert [" infra=false " in line for line in result_lines(caplog)] == [True, True]


def test_a_line_holds_no_text_of_an_issue(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.INFO):
        log_job_result(
            RoadmapJob.ALTERNATIVES,
            ISSUE_TEXT,
            None,
            ISSUE_TEXT,
            counts={ISSUE_TEXT: -3},
            names={"reason": ISSUE_TEXT},
        )

    assert result_lines(caplog) == [
        "roadmap job result: job=alternatives repo=none item=none result=other success=false "
        f"class=none infra=false first_pass=false other=0 reason=other pipeline=1 unit=- version={__version__}"
    ]


def test_each_intended_result_is_a_result_of_its_job() -> None:
    results: dict[RoadmapJob, set[str]] = {
        RoadmapJob.STAGE: {result.value for result in StageResult},
        RoadmapJob.IMPLEMENT: {result.value for result in ImplementResult},
        RoadmapJob.REFINE: {*(step.value for step in NextStep), "cannot_build"},
        RoadmapJob.REFINE_JUDGE: {verdict.value for verdict in JudgeVerdict},
        RoadmapJob.ALTERNATIVES: {verdict.value for verdict in Verdict},
        RoadmapJob.INTAKE: {result.value for result in CandidateResult},
        RoadmapJob.FIX_CHECKS: {result.value for result in FixChecksResult},
        RoadmapJob.FIX_CONFLICT: {result.value for result in FixConflictResult},
        RoadmapJob.REVIEW: {result.value for result in ReviewResult},
        RoadmapJob.JEV: {result.value for result in JevResult},
        RoadmapJob.CODE_REVIEW: {result.value for result in CodeReviewResult},
        RoadmapJob.GRADE_CHECK: {result.value for result in GradeCheckResult},
        RoadmapJob.INFRA_PLAN: {result.value for result in InfraPlanResult},
        RoadmapJob.INFRA_APPLY: {result.value for result in InfraApplyResult},
        RoadmapJob.DOCS_AUDIT: {result.value for result in FindingStepResult},
        RoadmapJob.PAGES_HEALTH: {result.value for result in FindingStepResult},
        RoadmapJob.BRAIN_DAILY: {result.value for result in BrainDailyResult},
    }
    if RetitleResult is not None and hasattr(RoadmapJob, "RETITLE"):
        results[RoadmapJob.RETITLE] = {result.value for result in RetitleResult}

    assert {job: SUCCESS_RESULTS[job] <= results[job] for job in RoadmapJob} == dict.fromkeys(
        RoadmapJob, True
    )


def test_the_docs_and_pages_steps_count_a_written_or_planned_run_as_a_success() -> None:
    """`docs_audit` and `pages_health` write `synced`, `planned`, `partial` or `failed`, and only
    `synced` and `planned` are a success (#8889)."""
    jobs = (RoadmapJob.DOCS_AUDIT, RoadmapJob.PAGES_HEALTH)

    assert (
        [job.value for job in jobs],
        {result.value for result in FindingStepResult},
        [SUCCESS_RESULTS[job] for job in jobs],
    ) == (
        ["docs_audit", "pages_health"],
        {"synced", "planned", "partial", "failed"},
        [frozenset({"synced", "planned"})] * 2,
    )


def test_infra_apply_result_enum_holds_applied_and_failed() -> None:
    """`RoadmapJob.INFRA_APPLY` and `InfraApplyResult` hold the infra apply outcomes (#8500)."""
    assert RoadmapJob.INFRA_APPLY.value == "infra_apply"
    assert {result.value for result in InfraApplyResult} == {"applied", "failed"}


# The next steps of refine that are no wait: the job failed (`retry`, `failed`), or refine changes
# no item (`none`). Each other next step is a wait that refine set (#6037).
REFINE_NO_WAIT = frozenset({NextStep.RETRY, NextStep.FAILED, NextStep.NONE})


def test_refine_counts_each_wait_as_a_success() -> None:
    """Each next step that is a wait is in the success set of refine, and no other next step is
    in it, so a new next step cannot be left out (#6037). `alternatives` waits on the verdict of
    the alternatives row (#2951). `edit` waits on a body edit: the body stops the design, and the
    job did not fail."""
    waits = {step.value for step in NextStep} - {step.value for step in REFINE_NO_WAIT}
    waits.add("cannot_build")

    assert SUCCESS_RESULTS[RoadmapJob.REFINE] == waits


def test_a_refine_wait_on_the_alternatives_verdict_is_a_first_pass(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The first try of refine that sets the next step `alternatives` is a first pass, and a try
    that sets `retry` is a failure (#6037)."""
    with caplog.at_level(logging.INFO):
        log_job_result(RoadmapJob.REFINE, "owner/repo", 7, "alternatives", counts={"tries": 1})
        log_job_result(RoadmapJob.REFINE, "owner/repo", 8, "retry", counts={"tries": 1})

    assert [line.split(" result=")[1].split(" tries=")[0] for line in result_lines(caplog)] == [
        "alternatives success=true class=none infra=false first_pass=true",
        "retry success=false class=none infra=false first_pass=false",
    ]


def test_result_line_serializes_per_run_tool_counts_without_arguments(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Refine, alternatives and retitle result lines serialize `tool_calls` by run index and tool name without arguments (#5460)."""
    import json

    from tests.support.roadmap_job_result import result_fields

    with caplog.at_level(logging.INFO):
        for job in (RoadmapJob.RETITLE, RoadmapJob.REFINE, RoadmapJob.ALTERNATIVES):
            log_job_result(
                job,
                "owner/repo",
                42,
                "retitled"
                if job is RoadmapJob.RETITLE
                else ("ready" if job is RoadmapJob.REFINE else "none"),
                tool_counts_by_run={1: {"read_file": 2, "grep": 1}, 2: {"read_file": 1}},
            )

    fields_list = result_fields(caplog)
    assert len(fields_list) == 3
    for fields in fields_list:
        parsed = json.loads(fields["tool_calls"])
        assert parsed == {"1": {"grep": 1, "read_file": 2}, "2": {"read_file": 1}}
        assert "SECRET_ARG" not in str(fields)


def test_one_chunk_retry_clears_the_first_pass_of_a_code_review_session(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A `code_review` line is a first pass only when `chunk_retries` and `fallbacks` are 0 (#5170)."""
    with caplog.at_level(logging.INFO):
        log_job_result(RoadmapJob.CODE_REVIEW, "owner/repo", None, "completed")
        log_job_result(
            RoadmapJob.CODE_REVIEW, "owner/repo", None, "completed", counts={"chunk_retries": 1}
        )
        log_job_result(
            RoadmapJob.CODE_REVIEW, "owner/repo", None, "completed", counts={"fallbacks": 1}
        )

    assert [(line["first_pass"], line["success"]) for line in result_fields(caplog)] == [
        ("true", "true"),
        ("false", "true"),
        ("false", "true"),
    ]


def test_result_line_preserves_model_and_route_with_colon_or_slash(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Served model and gateway route keep `:` and `/` up to 128 chars without space or `=` (#5176)."""
    from devops_cli.roadmap.job_result import attempt_context, record_attempt_ai
    from tests.support.roadmap_job_result import result_fields

    with caplog.at_level(logging.INFO), attempt_context() as ctx:
        assert (
            ctx.primary_model(),
            ctx.primary_route(),
            ctx.input_tokens_p50(),
            ctx.input_tokens_max(),
        ) == ("none", "none", None, None)
        record_attempt_ai(
            1200,
            0.0,
            model="qwen3.8:27b",
            route="local/qwen3.8:27b",
            input_tokens=1000,
        )
        log_job_result(RoadmapJob.INTAKE, "owner/repo", 10, "placed")

    with caplog.at_level(logging.INFO), attempt_context():
        record_attempt_ai(
            100,
            0.0,
            model="bad model=name",
            route="a" * 129,
            input_tokens=100,
        )
        log_job_result(RoadmapJob.INTAKE, "owner/repo", 11, "placed")

    first, second = result_fields(caplog)
    assert (
        first["model"],
        first["route"],
        first["models"],
        first["input_tokens_p50"],
        first["input_tokens_max"],
    ) == ("qwen3.8:27b", "local/qwen3.8:27b", "1", "1000", "1000")
    assert (second["model"], second["route"]) == ("other", "other")


def test_attempt_context_counts_models_and_input_token_percentiles(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Three requests from two models write most-frequent model, `models=2`, p50 and max (#5176)."""
    from devops_cli.roadmap.job_result import attempt_context, record_attempt_ai
    from tests.support.roadmap_job_result import result_fields

    with caplog.at_level(logging.INFO), attempt_context():
        record_attempt_ai(
            1050,
            0.01,
            model="deepseek-v4.1-flash-1214",
            route="openrouter/deepseek/deepseek-v4.1-flash-1214",
            input_tokens=1000,
        )
        record_attempt_ai(
            3100,
            0.01,
            model="qwen3.8:27b",
            route="local/qwen3.8:27b",
            input_tokens=3000,
        )
        record_attempt_ai(
            8200,
            0.02,
            model="deepseek-v4.1-flash-1214",
            route="openrouter/deepseek/deepseek-v4.1-flash-1214",
            input_tokens=8000,
        )
        log_job_result(
            RoadmapJob.IMPLEMENT, "owner/repo", 12, "drafted", counts={"repair_rounds": 0}
        )

    (line,) = result_fields(caplog)
    assert (
        line["model"],
        line["route"],
        line["models"],
        line["input_tokens_p50"],
        line["input_tokens_max"],
    ) == (
        "deepseek-v4.1-flash-1214",
        "openrouter/deepseek/deepseek-v4.1-flash-1214",
        "2",
        "3000",
        "8000",
    )


def test_stage_and_implement_write_effort_after_first_pass_and_other_jobs_omit_it(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Only `stage` and `implement` log `effort=` right after `first_pass=` (#6008)."""
    with caplog.at_level(logging.INFO):
        log_job_result(
            RoadmapJob.STAGE, "owner/repo", 1, "staged", counts={"plan_calls": 1}, effort="Low"
        )
        log_job_result(RoadmapJob.IMPLEMENT, "owner/repo", 2, "drafted", effort=None)
        log_job_result(RoadmapJob.REFINE, "owner/repo", 3, "ready", effort="High")

    lines = result_lines(caplog)
    assert " first_pass=true effort=low plan_calls=1 " in lines[0]
    assert " first_pass=true effort=none " in lines[1]
    assert " effort=" not in lines[2]


def test_item_effort_reads_effort_or_labels_and_rejects_free_text() -> None:
    """`item_effort` reads `Item.effort` or `effort/*` labels in lowercase and defaults to `none` (#6008)."""
    from devops_cli.roadmap.job_result import item_effort
    from devops_cli.roadmap.stores.store import Item

    assert item_effort(Item(number=1, title="t", url="u", effort="Low")) == "low"
    assert item_effort(Item(number=2, title="t", url="u", labels=("effort/high",))) == "high"
    assert item_effort(Item(number=3, title="t", url="u", effort="custom prose")) == "none"
    assert item_effort(None) == "none"


def test_a_job_writes_its_lines_to_stderr_as_json_with_a_time_and_a_level(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Loki read the plain line of a Job with level `unknown` and no time. The line has the form of
    a Service line: one JSON object with the time, the level and the line in `message` (#8410)."""
    with job_lines_to_stderr():
        log_job_result(RoadmapJob.STAGE, "owner/repo", 12, "staged")

    (line,) = capsys.readouterr().err.splitlines()
    record = json.loads(line)
    assert (
        record["level"],
        bool(record["time"]),
        record["logger"],
        record["message"].startswith("roadmap job result: job=stage repo=owner/repo item=#12"),
    ) == ("INFO", True, "devops_cli.roadmap.job_result", True)


def test_log_job_line_inside_job_lines_to_stderr_writes_json_with_level_and_time(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Plain status or error messages sent through `log_job_line` become single-line JSON (#8573)."""
    import logging

    from devops_cli.roadmap.job_result import log_job_line

    with job_lines_to_stderr():
        log_job_line("Skipped item #1", level=logging.WARNING)

    (line,) = capsys.readouterr().err.splitlines()
    record = json.loads(line)
    assert (record["level"], bool(record["time"]), record["logger"], record["message"]) == (
        "WARNING",
        True,
        "devops_cli.roadmap.job_result",
        "Skipped item #1",
    )


def test_first_pass_uses_row_attempt_keys_and_drops_dead_extensions_limit() -> None:
    """`FIRST_PASS` judges `FIX_CHECKS` by `fix_checks_attempt`, `FIX_CONFLICT` by
    `fix_conflict_attempt`, and removes dead `extensions` from `IMPLEMENT` (#7077)."""
    from devops_cli.roadmap.job_result import (
        FIRST_PASS,
        is_first_pass,
        render_job_results_block,
    )

    assert all(limit.count != "extensions" for limit in FIRST_PASS[RoadmapJob.IMPLEMENT])
    assert [limit.count for limit in FIRST_PASS[RoadmapJob.FIX_CHECKS]] == ["fix_checks_attempt"]
    assert [limit.count for limit in FIRST_PASS[RoadmapJob.FIX_CONFLICT]] == [
        "fix_conflict_attempt"
    ]
    assert is_first_pass(RoadmapJob.FIX_CHECKS, "repaired", {"attempt": 3, "fix_checks_attempt": 1})
    assert not is_first_pass(
        RoadmapJob.FIX_CHECKS, "repaired", {"attempt": 1, "fix_checks_attempt": 2}
    )
    assert is_first_pass(
        RoadmapJob.FIX_CONFLICT, "resolved", {"attempt": 3, "fix_conflict_attempt": 1}
    )
    assert not is_first_pass(
        RoadmapJob.FIX_CONFLICT, "resolved", {"attempt": 1, "fix_conflict_attempt": 2}
    )
    block = render_job_results_block()
    assert "fix_checks_attempt" in block
    assert "fix_conflict_attempt" in block
