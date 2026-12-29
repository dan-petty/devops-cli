"""Tool call error classes across roadmap workflows, attempt result lines, and grade reports (#5179)."""

from __future__ import annotations

import asyncio
import logging
import subprocess
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel
from pydantic_ai import Agent, ModelRetry
from pydantic_ai.capabilities import Hooks, LocalWorkspace
from pydantic_ai.exceptions import ToolFailed
from pydantic_ai.messages import ToolCallPart
from pydantic_ai.usage import UsageLimits
from pydantic_ai_harness.coder import Coder
from pydantic_ai_harness.shell import CommandFinishedEvent
from pydantic_ai_harness.wrap_up_at_limits import WrapUpAtLimits
from typer._click.exceptions import NoSuchOption

from devops_cli import __version__
from devops_cli.roadmap.agent_run import ToolErrorClass, ToolOutcome
from devops_cli.roadmap.failure import FailureClass
from devops_cli.roadmap.job_grade import GradeWindow
from devops_cli.roadmap.job_grade_report import grade_report, render_grade_report
from devops_cli.roadmap.job_result import (
    LINE_PREFIX,
    RoadmapJob,
    attempt_context,
    log_job_result,
    record_attempt_tool,
)
from devops_cli.roadmap.refine.refine_investigation import InvestigationTools, investigate
from devops_cli.roadmap.stage.stage_agent import StageRunLog, build_stage_agent
from devops_cli.roadmap.tool_metrics import (
    _ToolMetrics,
    command_class,
    emit_tool_call,
    observe_tool_calls,
    start_run,
)
from devops_cli.server.json_logs import JsonLogFormatter
from devops_cli.telemetry.instruments import (
    ROADMAP_SHELL_CALLS_TOTAL,
    ROADMAP_TOOL_ANSWER_CHARS,
    ROADMAP_TOOL_CALLS_PER_RUN,
    ROADMAP_TOOL_CALLS_TOTAL,
    ROADMAP_TOOL_CUTS_TOTAL,
    ROADMAP_TOOL_LIMIT_HITS_TOTAL,
)
from devops_cli.telemetry.usage_errors import record_usage_error
from tests.support.fakes.http import WebFake
from tests.support.fakes.loki import LokiFake
from tests.support.fakes.otlp import FakeCollector
from tests.support.model_script import ModelScript, say, tool_call
from tests.support.roadmap_job_grades import LOKI_URL, SERVICE_STREAM
from tests.support.roadmap_job_result import result_fields, result_lines
from tests.support.scripted_model import Script, call

pytestmark = pytest.mark.live("git")

REPO = "example/app"


def _init_git_repo(root: Path) -> str:
    (root / "src").mkdir(parents=True, exist_ok=True)
    (root / "src" / "a.py").write_text("x = 1\n", encoding="utf-8")
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=root, check=True)
    for key, val in (("user.email", "ci@example.com"), ("user.name", "CI")):
        subprocess.run(["git", "config", key, val], cwd=root, check=True)
    subprocess.run(["git", "config", "commit.gpgsign", "false"], cwd=root, check=True)
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=root, check=True)
    return subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=root, check=True, capture_output=True, text=True
    ).stdout.strip()


def _observed(row: str) -> Hooks[None]:
    """The hooks that count each tool call of an agent of the row."""
    return observe_tool_calls(Hooks[None](), row=row, toolset="coder")


class _Answer(BaseModel):
    summary: str


class _InnerClient:
    def chat_structured(self, *_args: Any, **_kwargs: Any) -> Any:
        return _Answer(summary="ok")


def test_counter_label_set_and_closed_error_classes(otlp: FakeCollector) -> None:
    """The counter carries row, tool, toolset, outcome, error_class with the closed 11 values."""
    expected_classes = {
        "none",
        "refused",
        "exit_nonzero",
        "timeout",
        "output_cap",
        "invalid_args",
        "model_error",
        "cli_usage",
        "index_unavailable",
        "fetch_failed",
        "fetch_limit",
    }
    assert {item.value for item in ToolErrorClass} == expected_classes

    start_run(("read_file",), row="stage", toolset="base")
    emit_tool_call(
        "read_file",
        row="stage",
        toolset="base",
        outcome=ToolOutcome.ERROR,
        error_class=ToolErrorClass.INVALID_ARGS,
    )

    points = otlp.points(ROADMAP_TOOL_CALLS_TOTAL.name)
    assert len(points) == 2
    for attrs, _ in points:
        assert set(attrs) == {"row", "tool", "toolset", "outcome", "error_class", "severity"}
        assert attrs["error_class"] in expected_classes


def test_refused_shell_call_emits_refused_outcome_and_class(otlp: FakeCollector) -> None:
    """A refused shell call emits outcome=refused and error_class=refused."""

    def run_command(command: str) -> str:
        raise ModelRetry(f"Command refused: {command}") from PermissionError("not allowed")

    script = ModelScript(tool_call("run_command", command="rm -rf /"), say("Stopped."))
    Agent(
        script.model(),
        tools=[run_command],
        capabilities=[_observed("implement")],
    ).run_sync("go")

    points = otlp.points(ROADMAP_TOOL_CALLS_TOTAL.name)
    assert any(
        attrs
        == {
            "row": "implement",
            "tool": "run_command",
            "toolset": "coder",
            "outcome": "refused",
            "error_class": "refused",
            "severity": "handled_error",
        }
        and val == 1.0
        for attrs, val in points
    )


def test_nonzero_exit_emits_exit_nonzero(otlp: FakeCollector) -> None:
    """A fake run_command exiting with 2 emits error_class=exit_nonzero."""

    def run_command(command: str) -> str:
        return "command failed\n[exit code: 2]"

    script = ModelScript(tool_call("run_command", command="pytest -q"), say("Failed."))
    Agent(
        script.model(),
        tools=[run_command],
        capabilities=[_observed("implement")],
    ).run_sync("go")

    points = otlp.points(ROADMAP_TOOL_CALLS_TOTAL.name)
    assert any(
        attrs
        == {
            "row": "implement",
            "tool": "run_command",
            "toolset": "coder",
            "outcome": "error",
            "error_class": "exit_nonzero",
            "severity": "handled_error",
        }
        and val == 1.0
        for attrs, val in points
    )


def _coder(
    script: ModelScript,
    workspace: Path,
    *,
    tools: list[Any] | None = None,
    hooks_lead: bool = False,
    limits: UsageLimits | None = None,
) -> ModelScript:
    """Run one Coder agent of the row `implement` over `workspace`, with the tool metrics of the
    row. `hooks_lead` lists the hooks capability before `Coder`, which is not how a builder of the
    Service lists them. `limits` also adds `WrapUpAtLimits`, as the builder of the Service does."""
    hooks = observe_tool_calls(Hooks[None](), row="implement", toolset="coder")
    coder = Coder[None](instructions="Go", repo_context=False, sub_agents=False)
    order = [hooks, coder] if hooks_lead else [coder, hooks]
    wrap_up = [WrapUpAtLimits[None]()] if limits is not None else []
    Agent(
        script.model(),
        output_type=str,
        tools=list(tools or []),
        capabilities=[LocalWorkspace(workspace), *wrap_up, *order],
    ).run_sync("go", usage_limits=limits)
    return script


def _one_shell_count(otlp: FakeCollector) -> tuple[str, str]:
    """The outcome and the error class of the one count of the tool `shell` of the row, which adds
    up to 1 with the 0 that `start_run` adds for the tool."""
    samples = [
        (attrs, val)
        for attrs, val in otlp.points(ROADMAP_TOOL_CALLS_TOTAL.name)
        if attrs["tool"] == "shell" and attrs["row"] == "implement"
    ]
    assert sum(val for _attrs, val in samples) == 1
    ((attrs, _val),) = [(attrs, val) for attrs, val in samples if val == 1]
    return attrs["outcome"], attrs["error_class"]


@pytest.mark.live("sh", "sleep", "test")
def test_coder_shell_exit_two_is_exit_nonzero(tmp_path: Path, otlp: FakeCollector) -> None:
    """A Coder shell call of `exit 2` is one count of outcome error and error_class exit_nonzero."""
    _coder(ModelScript(tool_call("shell", command="exit 2"), say("Done.")), tmp_path)

    assert _one_shell_count(otlp) == ("error", "exit_nonzero")


@pytest.mark.live("sh", "sleep", "test")
def test_coder_shell_exit_none_in_foreground_is_timeout(
    tmp_path: Path, otlp: FakeCollector
) -> None:
    """A foreground Coder shell call that ran past its wait is one count of error and timeout."""
    _coder(ModelScript(tool_call("shell", command="sleep 5", timeout=1), say("Done.")), tmp_path)

    assert _one_shell_count(otlp) == ("error", "timeout")


@pytest.mark.live("sh", "sleep", "test")
def test_coder_shell_exit_none_in_background_is_ok(tmp_path: Path, otlp: FakeCollector) -> None:
    """A background Coder shell call returns before its command ends, so it is one count of ok."""
    _coder(
        ModelScript(tool_call("shell", command="sleep 3", mode="background"), say("Done.")),
        tmp_path,
    )

    assert _one_shell_count(otlp) == ("ok", "none")


def big() -> str:
    """A tool whose answer is longer than the band of `ToolOutputLimits`."""
    return "x" * 70_000


def _run_accounting_calls(otlp: FakeCollector) -> dict[tuple[str, str, str], float]:
    """The value of each sample of the call counter, by tool, outcome and error class."""
    return {
        (attrs["tool"], attrs["outcome"], attrs["error_class"]): val
        for attrs, val in otlp.points(ROADMAP_TOOL_CALLS_TOTAL.name)
    }


@pytest.mark.live("sh", "test")
def test_coder_run_accounting_sends_zeros_cut_answer_size_and_calls_per_run(
    tmp_path: Path, otlp: FakeCollector
) -> None:
    """A Coder run adds 0 for each tool that no call used, the size that the model reads, one cut
    of `output_limits`, one `calls_per_run` sample and one count for each call."""
    script = _coder(
        ModelScript(tool_call("shell", command="true"), tool_call("big"), say("Done.")),
        tmp_path,
        tools=[big],
    )

    assert _run_accounting_calls(otlp) == {
        ("big", "ok", "none"): 1.0,
        ("shell", "ok", "none"): 1.0,
        ("edit_file", "ok", "none"): 0.0,
        ("grep", "ok", "none"): 0.0,
        ("list_files", "ok", "none"): 0.0,
        ("read_file", "ok", "none"): 0.0,
        ("write_file", "ok", "none"): 0.0,
    }
    (big_answer,) = [
        (attrs, val)
        for attrs, val in otlp.points(ROADMAP_TOOL_ANSWER_CHARS.name)
        if attrs["tool"] == "big"
    ]
    assert big_answer[1] == len(script.tool_answers()[-1])
    assert big_answer[1] < 70_000
    assert otlp.points(ROADMAP_TOOL_CUTS_TOTAL.name) == [
        ({"tool": "big", "row": "implement", "toolset": "coder", "cap": "output_limits"}, 1.0)
    ]
    assert otlp.points(ROADMAP_TOOL_CALLS_PER_RUN.name) == [
        ({"row": "implement", "toolset": "coder"}, 2.0)
    ]
    assert otlp.points(ROADMAP_TOOL_LIMIT_HITS_TOTAL.name) == []


@pytest.mark.live("sh", "test")
def test_coder_run_accounting_sends_zeros_cut_answer_size_and_calls_per_run_when_hooks_lead(
    tmp_path: Path, otlp: FakeCollector
) -> None:
    """A hooks capability before `Coder` reads the answer after the cut, so it counts no cut: the
    order of the capabilities is part of the contract."""
    script = _coder(
        ModelScript(tool_call("shell", command="true"), tool_call("big"), say("Done.")),
        tmp_path,
        tools=[big],
        hooks_lead=True,
    )

    (big_answer,) = [
        (attrs, val)
        for attrs, val in otlp.points(ROADMAP_TOOL_ANSWER_CHARS.name)
        if attrs["tool"] == "big"
    ]
    assert big_answer[1] == len(script.tool_answers()[-1])
    assert big_answer[1] < 70_000
    assert otlp.points(ROADMAP_TOOL_CUTS_TOTAL.name) == []
    assert otlp.points(ROADMAP_TOOL_CALLS_PER_RUN.name) == [
        ({"row": "implement", "toolset": "coder"}, 2.0)
    ]


def _limit_hits(otlp: FakeCollector) -> list[tuple[dict[str, str], float]]:
    return otlp.points(ROADMAP_TOOL_LIMIT_HITS_TOTAL.name)


@pytest.mark.live("sh", "test")
@pytest.mark.parametrize(
    ("limits", "limit"),
    [
        (UsageLimits(request_limit=4), "requests"),
        (UsageLimits(tool_calls_limit=3), "calls"),
    ],
)
def test_coder_run_that_wrapped_up_at_a_limit_sends_one_limit_hit(
    tmp_path: Path, otlp: FakeCollector, limits: UsageLimits, limit: str
) -> None:
    """A Coder run that `WrapUpAtLimits` ended at a request or a tool call limit sends one limit hit
    of that limit, and the calls of the run."""
    shell = tool_call("shell", command="true")
    _coder(ModelScript(shell, shell, shell, say("Done.")), tmp_path, limits=limits)

    assert _limit_hits(otlp) == [({"row": "implement", "toolset": "coder", "limit": limit}, 1.0)]


@pytest.mark.live("sh", "test")
def test_coder_run_under_a_limit_that_it_did_not_reach_sends_no_limit_hit(
    tmp_path: Path, otlp: FakeCollector
) -> None:
    """A Coder run that ends before its limit sends no limit hit."""
    _coder(
        ModelScript(tool_call("shell", command="true"), say("Done.")),
        tmp_path,
        limits=UsageLimits(request_limit=10),
    )

    assert _limit_hits(otlp) == []


_NO_CONTEXT: Any = None  # the listener of the finished event reads no run context


def _finished(call_id: str, exit_code: int = 2) -> CommandFinishedEvent:
    return CommandFinishedEvent(
        tool_call_id=call_id,
        pid=1,
        output_path="out",
        status_path="status",
        exit_code=exit_code,
        truncated=False,
    )


def test_shell_call_that_raises_after_its_finished_event_counts_once(
    otlp: FakeCollector,
) -> None:
    """The finished event counts a shell call. If the call raises after that event, the count of the
    raise adds none, so the call is 1 count and not 2."""
    seen: list[tuple[str, ToolOutcome, ToolErrorClass]] = []
    metrics = _ToolMetrics(row="implement", toolset="coder", seen=lambda *args: seen.append(args))
    metrics.reset()
    asyncio.run(metrics.on_finished(_NO_CONTEXT, _finished("c1")))

    metrics.count_raised(
        ToolCallPart("shell", {}, tool_call_id="c1"), ToolFailed("failed"), usage_before=0
    )
    metrics.count_raised(
        ToolCallPart("shell", {}, tool_call_id="c2"), ToolFailed("failed"), usage_before=0
    )

    assert [(tool, outcome) for tool, outcome, _cls in seen] == [
        ("shell", ToolOutcome.ERROR),
        ("shell", ToolOutcome.ERROR),
    ]
    assert metrics.calls == 2


def test_call_without_an_answer_sends_no_answer_size(otlp: FakeCollector) -> None:
    """A call with no answer adds no sample of the answer size and no cut."""
    metrics = _ToolMetrics(row="implement", toolset="coder")

    metrics.emit_answer("shell", "c1", None)

    assert otlp.points(ROADMAP_TOOL_ANSWER_CHARS.name) == []
    assert otlp.points(ROADMAP_TOOL_CUTS_TOTAL.name) == []


def test_invalid_arguments_counted_in_tool_wrapper(tmp_path: Path, otlp: FakeCollector) -> None:
    """Invalid planner tool arguments increment error_class=invalid_args via validation hooks."""
    tools = InvestigationTools(source=tmp_path, sha=_init_git_repo(tmp_path))
    script = Script(call("read_file", unexpected_field=123), _Answer(summary="done"))
    investigate(
        script.model(),
        "System.",
        "{}",
        tools,
        _Answer,
        row="stage",
        toolset="base",
        name="test_agent",
    )

    points = otlp.points(ROADMAP_TOOL_CALLS_TOTAL.name)
    assert any(
        attrs
        == {
            "row": "stage",
            "tool": "read_file",
            "toolset": "base",
            "outcome": "error",
            "error_class": "invalid_args",
            "severity": "handled_error",
        }
        and val >= 1.0
        for attrs, val in points
    )


def test_usage_error_in_tool_call_emits_cli_usage_class(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, otlp: FakeCollector
) -> None:
    """A devops usage error during a tool call records outcome=error, error_class=cli_usage."""
    monkeypatch.setenv("DEVOPS_CLI_USER_DATA_ROOT", str(tmp_path / "data"))

    def run_command(command: str) -> str:
        record_usage_error(NoSuchOption("--bad-flag"))
        return "Error: No such option: --bad-flag\n[exit code: 2]"

    script = ModelScript(
        tool_call("run_command", command="devops pr list --bad-flag"), say("Done.")
    )
    Agent(
        script.model(),
        tools=[run_command],
        capabilities=[_observed("implement")],
    ).run_sync("go")

    points = otlp.points(ROADMAP_TOOL_CALLS_TOTAL.name)
    assert any(
        attrs
        == {
            "row": "implement",
            "tool": "run_command",
            "toolset": "coder",
            "outcome": "error",
            "error_class": "cli_usage",
            "severity": "handled_error",
        }
        and val == 1.0
        for attrs, val in points
    )


def test_attempt_result_line_records_tool_calls_errors_and_top_tool(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """4 tool calls with 3 refused shell calls write tool_calls=4 tool_errors=3 tool_error_top=shell."""
    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.job_result"), attempt_context():
        record_attempt_tool("read_file", error_class=ToolErrorClass.NONE)
        record_attempt_tool("shell", error_class=ToolErrorClass.REFUSED)
        record_attempt_tool("shell", error_class=ToolErrorClass.REFUSED)
        record_attempt_tool("shell", error_class=ToolErrorClass.REFUSED)
        log_job_result(RoadmapJob.IMPLEMENT, REPO, 7, "stopped", failure=FailureClass.PLAN_DEFECT)

    (fields,) = result_fields(caplog)
    assert fields["tool_calls"] == "4"
    assert fields["tool_errors"] == "3"
    assert fields["tool_error_top"] == "shell"
    assert fields["tool_error_class"] == "refused"
    lines = result_lines(caplog)
    assert "tool_calls=4" in lines[0]
    assert "tool_errors=3" in lines[0]
    assert "tool_error_top=shell" in lines[0]


def test_grade_report_shows_tool_error_rates_and_top_failing_tools_under_80(
    web: WebFake, caplog: pytest.LogCaptureFixture
) -> None:
    """Workflow under 80 renders per-tool and per-version error rates, top 3 tools + error classes + attempt failure classes."""
    caplog.clear()
    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.job_result"):
        for idx in range(1, 21):
            with attempt_context():
                for _ in range(5):
                    record_attempt_tool("read_file", error_class=ToolErrorClass.NONE)
                log_job_result(
                    RoadmapJob.IMPLEMENT, REPO, idx, "drafted", counts={"repair_rounds": 0}
                )
        for idx in range(21, 26):
            with attempt_context():
                record_attempt_tool("shell", error_class=ToolErrorClass.REFUSED)
                record_attempt_tool("shell", error_class=ToolErrorClass.REFUSED)
                log_job_result(
                    RoadmapJob.IMPLEMENT, REPO, idx, "stopped", failure=FailureClass.PLAN_DEFECT
                )
        for idx in range(26, 29):
            with attempt_context():
                record_attempt_tool("run_command", error_class=ToolErrorClass.EXIT_NONZERO)
                log_job_result(
                    RoadmapJob.IMPLEMENT, REPO, idx, "stopped", failure=FailureClass.TYPES
                )
        for idx in range(29, 31):
            with attempt_context():
                record_attempt_tool("edit_file", error_class=ToolErrorClass.TIMEOUT)
                log_job_result(
                    RoadmapJob.IMPLEMENT, REPO, idx, "stopped", failure=FailureClass.TEST
                )

    loki = LokiFake()
    for record in caplog.records:
        if record.getMessage().startswith(LINE_PREFIX):
            loki.push(SERVICE_STREAM, JsonLogFormatter().format(record))
    loki.serve(web)

    report = grade_report(GradeWindow.D7, None, LOKI_URL)
    rendered = render_grade_report(report)

    row = next(w for w in report.workflows if w.job == "implement" and w.repo == REPO)
    assert len(row.top_failing_tools) == 3
    assert [t.tool for t in row.top_failing_tools] == ["shell", "run_command", "edit_file"]
    assert __version__ in rendered
    assert "shell" in rendered
    assert "refused" in rendered
    assert "run_command" in rendered
    assert "exit_nonzero" in rendered
    assert "edit_file" in rendered
    assert "timeout" in rendered
    assert "plan_defect" in rendered
    assert "types" in rendered


def test_workflow_dispatchers_emit_counter_for_refine_and_stage_agent(
    tmp_path: Path, otlp: FakeCollector
) -> None:
    """Each workflow giving tools to a model emits devops_cli_roadmap_tool_calls_total for its row."""
    repo = tmp_path / "repo"
    sha = _init_git_repo(repo)

    # 1. Refine row
    investigate(
        Script(call("list_files", directory="src"), _Answer(summary="ok")).model(),
        "System.",
        "{}",
        InvestigationTools(source=repo, sha=sha),
        _Answer,
        row="refine",
        toolset="refine",
        name="test_agent",
    )
    # 2. Stage agent (coder toolset)
    stage_agent = build_stage_agent(
        ModelScript(tool_call("read_file", path="src/a.py"), say("Done.")).model(),
        repo,
        env={"HOME": str(tmp_path / "home")},
        instructions="Go",
        window=8000,
        log=StageRunLog(),
    )
    stage_agent.run_sync("go")
    # 3. Alternatives row
    investigate(
        Script(call("list_files", directory="src"), _Answer(summary="ok")).model(),
        "System.",
        "{}",
        InvestigationTools(source=repo, sha=sha),
        _Answer,
        row="alternatives",
        toolset="alternatives",
        name="test_agent",
    )

    # 4. Fix-checks row
    def read_file(path: str) -> str:
        return "ok"

    Agent(
        ModelScript(tool_call("read_file", path="src/a.py"), say("Done.")).model(),
        tools=[read_file],
        capabilities=[_observed("fix_checks")],
    ).run_sync("go")

    points = otlp.points(ROADMAP_TOOL_CALLS_TOTAL.name)
    rows_seen = {attrs["row"] for attrs, val in points if val > 0}
    assert {"refine", "stage", "alternatives", "fix_checks"}.issubset(rows_seen)


def test_tool_error_classification_helpers_and_edge_cases(
    tmp_path: Path, otlp: FakeCollector
) -> None:
    """Cover timeout/output_cap/model_error/cli_usage classification in helpers, runner, and stage_agent."""
    from fastmcp import FastMCP
    from pydantic import ValidationError
    from pydantic_ai.messages import ToolReturnPart
    from typer._click.exceptions import MissingParameter, UsageError

    from devops_cli.roadmap.agent_run import RunTrace, ToolCallRecord, classify_tool_answer_error
    from devops_cli.roadmap.mcp import RoadmapMcpToolset
    from devops_cli.roadmap.tool_metrics import error_class_from_exception

    assert (
        classify_tool_answer_error("The path ../x is outside the repository.")
        == ToolErrorClass.REFUSED
    )
    assert classify_tool_answer_error("The command ran out of time.") == ToolErrorClass.TIMEOUT
    assert (
        classify_tool_answer_error("The file x is too large to read.") == ToolErrorClass.OUTPUT_CAP
    )
    assert (
        classify_tool_answer_error("The argument x is no commit hash.")
        == ToolErrorClass.INVALID_ARGS
    )
    assert (
        classify_tool_answer_error("devops usage error: No such option") == ToolErrorClass.CLI_USAGE
    )
    assert (
        classify_tool_answer_error("Model call failed unexpectedly") == ToolErrorClass.MODEL_ERROR
    )
    assert classify_tool_answer_error("Command failed cleanly") == ToolErrorClass.EXIT_NONZERO

    assert error_class_from_exception(UsageError("bad")) is ToolErrorClass.CLI_USAGE
    assert error_class_from_exception(PermissionError("no")) is ToolErrorClass.REFUSED
    assert error_class_from_exception(TimeoutError("late")) is ToolErrorClass.TIMEOUT
    assert error_class_from_exception(RuntimeError("x")) is ToolErrorClass.EXIT_NONZERO
    with pytest.raises(ValidationError, match="summary") as val_err:
        _Answer.model_validate({})
    assert error_class_from_exception(val_err.value) is ToolErrorClass.INVALID_ARGS

    # A timeout of a shell
    def run_command(command: str) -> str:
        return "[Command timed out after 10 seconds.]"

    Agent(
        ModelScript(tool_call("run_command", command="timeout"), say("Done.")).model(),
        tools=[run_command],
        capabilities=[_observed("implement")],
    ).run_sync("go")

    # Stage agent error branches: nonzero exit, invalid args, and usage error
    repo = tmp_path / "stage_repo"
    sha = _init_git_repo(repo)
    stage_agent = build_stage_agent(
        ModelScript(
            tool_call("read_file", path="../outside"),
            tool_call("read_file", unexpected_arg="bad"),
            say("Done."),
        ).model(),
        repo,
        env={"HOME": str(tmp_path / "stage_home")},
        instructions="Go",
        window=8000,
        log=StageRunLog(),
    )
    stage_agent.run_sync("go")

    # investigate tool_execute catching usage_error_sequence delta and UsageError
    tools = InvestigationTools(source=repo, sha=sha)
    trace = RunTrace()
    investigate(
        Script(call("search_code", text="x"), _Answer(summary="ok")).model(),
        "System.",
        "{}",
        tools,
        _Answer,
        trace=trace,
        name="test_agent",
    )
    assert trace.tool_calls[-1].outcome in (ToolOutcome.EMPTY, ToolOutcome.OK)

    # MCP UsageError and ValueError branches via RoadmapMcpToolset
    from pydantic_ai.models.test import TestModel

    server = FastMCP("usage-test")

    @server.tool
    def cli_tool() -> str:
        record_usage_error(MissingParameter(param_type="option"))
        return "bad option"

    @server.tool
    def value_tool() -> str:
        raise ValueError("bad value")

    from pydantic_ai.messages import ModelRequest, ModelResponse

    toolset = RoadmapMcpToolset(server, timeout_seconds=5.0)
    cli_res = Agent(TestModel(call_tools=["cli_tool"]), toolsets=[toolset]).run_sync("go")
    val_res = Agent(TestModel(call_tools=["value_tool"]), toolsets=[toolset]).run_sync("go")
    mcp_trace = RunTrace()
    mcp_trace.absorb(cli_res.all_messages(), tools=toolset.tool_names)
    mcp_trace.absorb(val_res.all_messages(), tools=toolset.tool_names)
    assert [c.error_class for c in mcp_trace.tool_calls] == [
        ToolErrorClass.CLI_USAGE,
        ToolErrorClass.EXIT_NONZERO,
    ]
    explicit_trace = RunTrace()
    explicit_trace.absorb(
        [
            ModelResponse(
                parts=[
                    ToolCallPart("read_file", "{}", tool_call_id="c1"),
                    ToolCallPart("search_code", "{}", tool_call_id="c2"),
                ]
            ),
            ModelRequest(
                parts=[
                    ToolReturnPart(
                        "read_file",
                        "denied",
                        tool_call_id="c1",
                        metadata={"outcome": ToolOutcome.REFUSED},
                    ),
                    ToolReturnPart(
                        "search_code",
                        "slow",
                        tool_call_id="c2",
                        metadata={"outcome": ToolOutcome.ERROR, "error_class": "timeout"},
                    ),
                ]
            ),
        ],
        tools={"read_file", "search_code"},
    )
    assert [c.error_class for c in explicit_trace.tool_calls] == [
        ToolErrorClass.REFUSED,
        ToolErrorClass.TIMEOUT,
    ]
    assert ToolCallRecord("x", "{}").error_class is ToolErrorClass.NONE

    points = otlp.points(ROADMAP_TOOL_CALLS_TOTAL.name)
    classes_seen = {attrs["error_class"] for attrs, val in points if val > 0}
    assert {"timeout", "refused", "invalid_args"}.issubset(classes_seen)


def _shell_command_run(command: str, exit_code: int = 1) -> tuple[_ToolMetrics, Any]:
    """Run one shell call of `command` through the hooks, with a finished event of `exit_code`,
    inside a span. Returns the metrics and the span."""
    from opentelemetry.sdk.trace import TracerProvider

    metrics = _ToolMetrics(row="implement", toolset="coder")
    metrics.reset()
    call = ToolCallPart("shell", {"command": command}, tool_call_id="c1")

    async def handler(_args: Any) -> str:
        await metrics.on_finished(_NO_CONTEXT, _finished("c1", exit_code=exit_code))
        return "out"

    tracer = TracerProvider().get_tracer("test")
    with tracer.start_as_current_span("execute_tool shell") as span:
        asyncio.run(
            metrics.on_execute(
                _NO_CONTEXT,
                call=call,
                tool_def=None,  # type: ignore[arg-type]
                args={"command": command},
                handler=handler,
            )
        )
    return metrics, span


def test_shell_call_records_command_class_without_arguments(otlp: FakeCollector) -> None:
    """`pytest -x tests/secret_path` is the class `pytest` with the exit class, and no label or
    span attribute holds the argument text (#10594)."""
    _metrics, span = _shell_command_run("pytest -x tests/secret_path")

    points = [
        (attrs, val) for attrs, val in otlp.points(ROADMAP_SHELL_CALLS_TOTAL.name) if val == 1
    ]
    assert [attrs["command_class"] for attrs, _ in points] == ["pytest"]
    assert points[0][0]["error_class"] == "exit_nonzero"
    assert "secret_path" not in repr(points) + repr(dict(span.attributes or {}))
    assert (span.attributes or {})["shell.command_class"] == "pytest"


def test_shell_call_records_command_class_on_the_tool_counter(otlp: FakeCollector) -> None:
    """A failed `pytest` shell call carries `command_class` on the tool counter, and no label holds
    the argument text (#10575)."""
    _shell_command_run("pytest -q tests/secret_path")

    points = [(attrs, val) for attrs, val in otlp.points(ROADMAP_TOOL_CALLS_TOTAL.name) if val == 1]
    assert points == [
        (
            {
                "row": "implement",
                "tool": "shell",
                "toolset": "coder",
                "outcome": "error",
                "error_class": "exit_nonzero",
                "severity": "handled_error",
                "command_class": "pytest",
            },
            1.0,
        )
    ]
    assert "secret_path" not in repr(points)


def test_refused_shell_call_records_command_class_on_the_tool_counter(
    otlp: FakeCollector,
) -> None:
    """A refused persistent `shell` call carries the `command_class` of its command on the tool
    counter (#10575)."""

    def shell(command: str) -> str:
        raise ModelRetry(f"Command refused: {command}") from PermissionError("not allowed")

    script = ModelScript(tool_call("shell", command="pytest -q"), say("Stopped."))
    Agent(
        script.model(),
        tools=[shell],
        capabilities=[_observed("implement")],
    ).run_sync("go")

    points = [(attrs, val) for attrs, val in otlp.points(ROADMAP_TOOL_CALLS_TOTAL.name) if val == 1]
    assert points == [
        (
            {
                "row": "implement",
                "tool": "shell",
                "toolset": "coder",
                "outcome": "refused",
                "error_class": "refused",
                "severity": "handled_error",
                "command_class": "pytest",
            },
            1.0,
        )
    ]


def test_shell_command_class_is_other_outside_the_list() -> None:
    """A word outside the fixed list, a path to a listed tool and a secret are bounded (#10594)."""
    assert command_class("frobnicate --now") == "other"
    assert command_class("/usr/bin/git status") == "git"
    assert command_class("FOO=1 make test") == "make"
    assert command_class("ghp_" + "a" * 36) == "other"
    assert command_class("") == "other"


def test_command_class_names_the_command_after_cd() -> None:
    """A leading `cd` does not hide the command that runs (#12103)."""
    assert command_class("cd /work/repo && pytest -q tests/x.py") == "pytest"
    assert command_class("cd /work/repo; git status") == "git"
    assert command_class("cd /work/repo") == "cd"


def test_command_class_names_no_command_inside_a_substitution() -> None:
    """A substitution that is no `command` node, such as the value of an assignment or a `for`
    list or a process substitution, gives no command class (#12103)."""
    assert command_class("ROOT=$(git rev-parse HEAD); cd repo && pytest -q") == "pytest"
    assert command_class("ROOT=`git rev-parse HEAD`; cd repo && pytest -q") == "pytest"
    assert command_class("for f in $(ls); do pytest -q; done") == "pytest"
    assert command_class("diff <(git show HEAD:a) b") == "diff"


def test_command_class_names_the_command_after_uv_run() -> None:
    """`uv run <command>` takes the class of `<command>`, and an option keeps `uv` (#12103)."""
    assert command_class("cd /work/repo && uv run pytest -q") == "pytest"
    assert command_class("uv run pytest -q") == "pytest"
    assert command_class("uv run --no-sync pytest -q") == "uv"
    assert command_class("uv sync") == "uv"


def test_command_class_of_a_path_command_keeps_no_argument() -> None:
    """A path command gives `other`, and no argument reaches the class (#12103)."""
    result = command_class("cd /work/repo && ./tool tests/secret_path")
    assert result == "other"
    assert "secret_path" not in result


def test_command_class_falls_back_to_the_first_word_on_a_parse_error() -> None:
    """A command that the Bash parser cannot parse keeps the first-word class (#12103)."""
    assert command_class('uv run pytest -q "unterminated') == "uv"


@pytest.mark.parametrize(
    ("command", "exit_code", "outcome", "error_class"),
    [
        ("grep -rn needle src", 1, "empty", "none"),
        ("rg needle", 1, "empty", "none"),
        ("test -f missing.txt", 1, "empty", "none"),
        ("diff a b", 1, "empty", "none"),
        ("grep -rn needle src", 2, "error", "exit_nonzero"),
        ("diff a b", 2, "error", "exit_nonzero"),
        ("pytest -x", 1, "error", "exit_nonzero"),
        ("cat missing.txt", 1, "error", "exit_nonzero"),
        ("cd /work/repo && grep -rn needle src", 1, "empty", "none"),
        ("cd /work/repo && uv run test -f missing.txt", 1, "empty", "none"),
        ("cd /work/repo && test -f x && grep -rn needle src", 1, "empty", "none"),
        ("cd /work/repo && test -f x && pytest -q", 1, "error", "exit_nonzero"),
        ("cd /work/repo && pytest -q && test -f x", 1, "error", "exit_nonzero"),
        ("test -f x && pytest -q", 1, "error", "exit_nonzero"),
    ],
)
def test_a_shell_exit_of_1_of_a_search_or_compare_command_is_empty(
    otlp: FakeCollector, command: str, exit_code: int, outcome: str, error_class: str
) -> None:
    """`grep`, `rg`, `test` and `diff` exit 1 for no match or a difference, which is an answer.
    Exit 2, any other command and a list with another command keep `error` (#10636, #12103)."""
    _shell_command_run(command, exit_code)

    counts = [
        attrs
        for attrs, val in otlp.points(ROADMAP_TOOL_CALLS_TOTAL.name)
        if val == 1 and attrs["tool"] == "shell"
    ]
    assert [(a["outcome"], a["error_class"]) for a in counts] == [(outcome, error_class)]
    shell = [a for a, val in otlp.points(ROADMAP_SHELL_CALLS_TOTAL.name) if val == 1]
    assert [a["error_class"] for a in shell] == [error_class]


@pytest.mark.parametrize(
    ("outcome", "error_class", "severity"),
    [
        (ToolOutcome.OK, ToolErrorClass.NONE, "ok"),
        (ToolOutcome.EMPTY, ToolErrorClass.NONE, "ok"),
        (ToolOutcome.REFUSED, ToolErrorClass.REFUSED, "handled_error"),
        (ToolOutcome.ERROR, ToolErrorClass.EXIT_NONZERO, "handled_error"),
        (ToolOutcome.ERROR, ToolErrorClass.TIMEOUT, "handled_error"),
        (ToolOutcome.ERROR, ToolErrorClass.INVALID_ARGS, "handled_error"),
        (ToolOutcome.ERROR, ToolErrorClass.CLI_USAGE, "handled_error"),
        (ToolOutcome.ERROR, ToolErrorClass.INDEX_UNAVAILABLE, "handled_error"),
        (ToolOutcome.ERROR, ToolErrorClass.FETCH_FAILED, "handled_error"),
        (ToolOutcome.ERROR, ToolErrorClass.FETCH_LIMIT, "handled_error"),
        (ToolOutcome.ERROR, ToolErrorClass.MODEL_ERROR, "unhandled_error"),
        (ToolOutcome.ERROR, ToolErrorClass.OUTPUT_CAP, "unhandled_error"),
    ],
)
def test_a_tool_call_carries_its_severity(
    outcome: ToolOutcome, error_class: ToolErrorClass, severity: str, otlp: FakeCollector
) -> None:
    """A refusal and each designed failure is `handled_error`; an exception in the tool is
    `unhandled_error`; a tool call has no warning level (#10631)."""
    emit_tool_call(
        "read_file", row="stage", toolset="base", outcome=outcome, error_class=error_class
    )

    ((attrs, _),) = otlp.points(ROADMAP_TOOL_CALLS_TOTAL.name)
    assert attrs["severity"] == severity
