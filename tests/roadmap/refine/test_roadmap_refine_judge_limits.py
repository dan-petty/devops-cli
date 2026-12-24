"""The run of the refine review has its own small budget and counts its tool calls (#9194)."""

from __future__ import annotations

import logging
import subprocess
from pathlib import Path
from typing import Any

import pytest
from pydantic_ai.messages import ModelResponse, TextPart, ThinkingPart, ToolCallPart

from devops_cli.ai.client.models import (
    AgentLimitReachedError,
    AIClientError,
    OutputTokenLimitError,
    StructuredOutputValidationError,
)
from devops_cli.config.constants import (
    CONST_AI_OUTPUT_LIMIT_ATTEMPTS,
    CONST_ROADMAP_REFINE_INVESTIGATION_MAX_REQUESTS,
    CONST_ROADMAP_REFINE_JUDGE_MAX_REQUESTS,
    CONST_ROADMAP_REFINE_JUDGE_MAX_TOOL_CALLS,
)
from devops_cli.roadmap.failure import FailureClass, StepName, failure_class_of
from devops_cli.roadmap.refine import refine_investigation
from devops_cli.roadmap.refine.refine import (
    AcceptanceCriterion,
    CannotBuild,
    RefineFailure,
    RefinementProposal,
    apply_refine,
    plan_refine,
)
from devops_cli.roadmap.refine.refine_judge import judge
from devops_cli.roadmap.stage.stage_verify import Verification
from devops_cli.roadmap.stores.store import JudgeVerdict, RefineRecordKey
from devops_cli.telemetry.instruments import ROADMAP_TOOL_CALLS_TOTAL
from tests.support.fakes.otlp import FakeCollector
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.roadmap_job_result import result_fields
from tests.support.roadmap_refine import REPO, MockLLMClient, record_alternatives_check, seed_item
from tests.support.scripted_model import Script, call

pytestmark = [pytest.mark.usefixtures("keyring_store"), pytest.mark.live("git")]

_CANNOT_BUILD = CannotBuild(reason="Missing helper", evidence="No helper in the code.")


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True)


def _source(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "README.md").write_text("# Project\n", encoding="utf-8")
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "remote", "add", "origin", f"https://github.com/{REPO}.git")
    for key, value in (("user.email", "ci@example.com"), ("user.name", "CI")):
        _git(repo, "config", key, value)
    _git(repo, "config", "commit.gpgsign", "false")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "init")
    return repo


def _run_judge(store: InMemoryRoadmapStore, source: Path, script: Script) -> Any:
    item = store.item(seed_item(store, "New", "P1-High"))
    assert item is not None
    return judge(
        lambda: script.model(),
        item,
        "Body.",
        None,
        source,
        unchanged=False,
        repo=REPO,
        cannot_build=_CANNOT_BUILD,
    )


def test_a_judge_that_calls_tools_without_end_stops_at_its_own_limit(
    tmp_path: Path, store: InMemoryRoadmapStore
) -> None:
    """The review stops at the requests of the judge, not at the requests of an investigation,
    and a stopped review approves no item (#9194)."""
    script = Script(call("read_file", path="README.md"))

    with pytest.raises(AIClientError, match="stopped with no verdict"):
        _run_judge(store, _source(tmp_path), script)

    assert 0 < len(script.seen) <= CONST_ROADMAP_REFINE_JUDGE_MAX_REQUESTS
    assert CONST_ROADMAP_REFINE_JUDGE_MAX_REQUESTS < CONST_ROADMAP_REFINE_INVESTIGATION_MAX_REQUESTS
    assert CONST_ROADMAP_REFINE_JUDGE_MAX_TOOL_CALLS >= CONST_ROADMAP_REFINE_JUDGE_MAX_REQUESTS


def test_the_result_line_of_the_judge_counts_its_tool_calls(
    tmp_path: Path,
    store: InMemoryRoadmapStore,
    caplog: pytest.LogCaptureFixture,
    otlp: FakeCollector,
) -> None:
    """A review that makes 2 tool calls logs `tool_calls=2` and counts each call for the toolset
    `judge` of the row refine (#9194)."""
    script = Script(
        call("read_file", path="README.md"),
        call("search_code", pattern="Project"),
        Verification(findings=[]),
    )

    with caplog.at_level(logging.INFO):
        verdict, _ = _run_judge(store, _source(tmp_path), script)

    lines = [line for line in result_fields(caplog) if line["job"] == "refine_judge"]
    points = otlp.points(ROADMAP_TOOL_CALLS_TOTAL.name)
    counted = {
        attrs["tool"]
        for attrs, value in points
        if attrs["row"] == "refine" and attrs["toolset"] == "judge" and value > 0
    }
    assert (verdict, [line["tool_calls"] for line in lines], counted) == (
        JudgeVerdict.APPROVED,
        ["2"],
        {"read_file", "search_code"},
    )


def test_the_spend_of_the_judge_keeps_its_type_and_stage(
    tmp_path: Path, store: InMemoryRoadmapStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The review runs through `investigate`, and its spend records keep the type `judge`, the
    stage `refine` and the agent name `refine_judge` (#9194, #9215)."""
    built: list[dict[str, Any]] = []
    real = refine_investigation.build_agent

    def _spy(*args: Any, **kwargs: Any) -> Any:
        built.append({key: kwargs.get(key) for key in ("request_type", "stage", "name")})
        return real(*args, **kwargs)

    monkeypatch.setattr(refine_investigation, "build_agent", _spy)

    _run_judge(store, _source(tmp_path), Script(Verification(findings=[])))

    assert built == [{"request_type": "judge", "stage": "refine", "name": "refine_judge"}]


def test_a_judge_that_overshoots_tool_calls_limit_in_a_parallel_batch_wraps_up_with_a_verdict(
    tmp_path: Path, store: InMemoryRoadmapStore, caplog: pytest.LogCaptureFixture
) -> None:
    """When 25 tool calls have run (5 left, above TURN_CALLS=4) and the model emits 6 parallel
    calls, the judge drops the unexecuted batch and asks once without tools for its verdict."""
    five = ModelResponse(
        parts=[ToolCallPart(tool_name="read_file", args={"path": "README.md"}) for _ in range(5)]
    )
    six = ModelResponse(
        parts=[ToolCallPart(tool_name="search_code", args={"pattern": "Project"}) for _ in range(6)]
    )
    script = Script(five, five, five, five, five, six, without_tools=Verification(findings=[]))

    with caplog.at_level(logging.INFO):
        verdict, findings = _run_judge(store, _source(tmp_path), script)

    lines = [line for line in result_fields(caplog) if line["job"] == "refine_judge"]
    assert (
        verdict,
        findings,
        [line["result"] for line in lines],
        [line["tool_calls"] for line in lines],
    ) == (
        JudgeVerdict.APPROVED,
        (),
        ["approved"],
        ["25"],
    )


def test_a_stopped_judge_raises_limit_reached_and_logs_its_error_result_line(
    tmp_path: Path, store: InMemoryRoadmapStore, caplog: pytest.LogCaptureFixture
) -> None:
    """A judge that spends its budget raises `AgentLimitReachedError` (`limit_reached`, step
    `judge`) and logs one `refine_judge` error result line with its tool call count."""
    script = Script(call("read_file", path="README.md"))

    with caplog.at_level(logging.INFO):
        with pytest.raises(AgentLimitReachedError, match="stopped with no verdict") as exc_info:
            _run_judge(store, _source(tmp_path), script)

    exc = exc_info.value
    lines = [line for line in result_fields(caplog) if line["job"] == "refine_judge"]
    assert (
        isinstance(exc, AIClientError),
        failure_class_of(exc),
        exc.step,
        "AGENT_LIMIT_REACHED" in exc.reason,
        [(line["result"], line["class"]) for line in lines],
        int(lines[0]["tool_calls"]) > 0,
    ) == (
        True,
        FailureClass.LIMIT_REACHED,
        StepName.JUDGE.value,
        True,
        [("error", FailureClass.LIMIT_REACHED.value)],
        True,
    )


def test_a_judge_whose_replies_the_output_limit_cut_raises_the_output_limit_error(
    tmp_path: Path, store: InMemoryRoadmapStore, caplog: pytest.LogCaptureFixture
) -> None:
    """A judge whose reply and second reply the output token limit cut is a fault of the reply
    and not of the provider: the class is `output_cap` (#10902)."""
    cut = ModelResponse(parts=[ThinkingPart(content="loop")], finish_reason="length")
    script = Script(cut, reports_input=True)

    with caplog.at_level(logging.INFO):
        with pytest.raises(OutputTokenLimitError, match="stopped with no verdict") as exc_info:
            _run_judge(store, _source(tmp_path), script)

    lines = [line for line in result_fields(caplog) if line["job"] == "refine_judge"]
    assert (
        exc_info.value.step,
        [(line["result"], line["class"]) for line in lines],
        len(script.seen),
    ) == (
        StepName.JUDGE.value,
        [("error", FailureClass.OUTPUT_CAP.value)],
        CONST_AI_OUTPUT_LIMIT_ATTEMPTS,
    )


def test_a_judge_that_exhausts_output_retries_raises_parser_error_and_logs_error_result(
    tmp_path: Path, store: InMemoryRoadmapStore, caplog: pytest.LogCaptureFixture
) -> None:
    """A judge that stops on output validation retries raises `StructuredOutputValidationError`
    (`parser`, step `judge`) and logs one `refine_judge` error line."""
    script = Script(ModelResponse(parts=[TextPart(content="not json")]))

    with caplog.at_level(logging.INFO):
        with pytest.raises(
            StructuredOutputValidationError, match="stopped with no verdict"
        ) as exc_info:
            _run_judge(store, _source(tmp_path), script)

    exc = exc_info.value
    lines = [line for line in result_fields(caplog) if line["job"] == "refine_judge"]
    assert (
        failure_class_of(exc),
        exc.step,
        [(line["result"], line["class"]) for line in lines],
    ) == (
        FailureClass.PARSER,
        StepName.JUDGE.value,
        [("error", FailureClass.PARSER.value)],
    )


def test_refine_records_judge_step_and_limit_reached_class_when_review_stops(
    tmp_path: Path, store: InMemoryRoadmapStore
) -> None:
    """When `refine_judge` stops on its budget, refine records `refine.failed_step=judge` and
    `refine.failed_class=limit_reached` instead of `investigate` and `provider`."""
    source = _source(tmp_path)
    number = seed_item(store, "New", "P1-High")
    record_alternatives_check(store, number, "none")
    proposal = RefinementProposal(
        problem_statement="Update README.md.",
        existing_tool="Use git.",
        acceptance_criteria=[
            AcceptanceCriterion(
                name="Heading",
                requirement="README.md SHALL hold the updated heading.",
                scenario="A person reads README.md",
                when="a person reads README.md",
                then="the updated heading is in README.md",
            )
        ],
        fits_one_pr=True,
    )
    judge_script = Script(call("read_file", path="README.md"))

    plan = plan_refine(
        store,
        repo=REPO,
        source=source,
        model=MockLLMClient(proposal),
        verifier=judge_script.model(),
        item_number=number,
    )
    apply_refine(store, plan)

    assert len(plan.failed_items) == 1
    failure: RefineFailure = plan.failed_items[0]
    record = store.item(number).job_record  # type: ignore[union-attr]
    assert (
        failure.error,
        failure.failure_class,
        failure.step,
        failure.item_caused,
        record.get(RefineRecordKey.FAILED_STEP),
        record.get(RefineRecordKey.FAILED_CLASS),
    ) == (
        "AgentLimitReachedError",
        FailureClass.LIMIT_REACHED,
        StepName.JUDGE,
        False,
        StepName.JUDGE.value,
        FailureClass.LIMIT_REACHED.value,
    )


def test_agent_limit_reached_error_without_limit_and_judge_provider_error(
    tmp_path: Path, store: InMemoryRoadmapStore, caplog: pytest.LogCaptureFixture
) -> None:
    """`AgentLimitReachedError` formats `.reason` without a limit name, and a provider error inside
    `refine_judge` sets step `judge` and logs a `refine_judge` error line."""
    from pydantic_ai.exceptions import ModelHTTPError

    assert AgentLimitReachedError("budget spent").reason == "AGENT_LIMIT_REACHED"

    script = Script(ModelHTTPError(status_code=503, model_name="fake", body={"error": "down"}))
    with caplog.at_level(logging.INFO):
        with pytest.raises(AIClientError) as exc_info:
            _run_judge(store, _source(tmp_path), script)

    lines = [line for line in result_fields(caplog) if line["job"] == "refine_judge"]
    assert (
        exc_info.value.step,
        [(line["result"], line["class"]) for line in lines],
    ) == (StepName.JUDGE.value, [("error", FailureClass.PROVIDER.value)])
