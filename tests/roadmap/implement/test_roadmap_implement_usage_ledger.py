"""Step-shell usage-error ledger forwarding into job telemetry (#5453)."""

from __future__ import annotations

import json
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from pydantic_ai.workspaces import CommandResult
from pydantic_ai.workspaces.local import LocalWorkspaceBackend

from devops_cli.roadmap.implement.implement_shell import shell_environment
from devops_cli.roadmap.implement.implement_step import StepStatus, run_step
from tests.support.fakes.otlp import FakeCollector, plain_attributes
from tests.support.fakes.process import ProcessFake
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.implement_step import WINDOW, the_whole_group
from tests.support.model_script import ModelScript, say, tool_call, tool_calls

pytestmark = pytest.mark.usefixtures("keyring_store")

_COUNTER = "devops_cli_usage_error_total"
_LOG_BODY = "cli_usage_error"
_TEST_VERSION = "0.1.0"


def _ledger_file(home: Path) -> Path:
    return home / ".local" / "share" / "devops-cli" / "usage-errors.jsonl"


def _usage_payload(
    *,
    kind: str = "unknown_command",
    command_path: str = "ci",
    name: str | None = "constructz",
    suggestion: str | None = "constructs",
    hinted: bool = False,
    caller: str = "agent",
    agent_tool: str | None = "devops_implement",
    version: str = _TEST_VERSION,
) -> dict[str, Any]:
    return {
        "at": datetime.now(UTC).replace(microsecond=0).isoformat(),
        "kind": kind,
        "command_path": command_path,
        "name": name,
        "suggestion": suggestion,
        "hinted": hinted,
        "caller": caller,
        "agent_tool": agent_tool,
        "version": version,
    }


def _usage_logs(otlp: FakeCollector) -> list[dict[str, Any]]:
    return [
        {k: v for k, v in plain_attributes(record["attributes"]).items() if k.startswith("usage.")}
        for record in otlp.log_records
        if record["body"]["stringValue"] == _LOG_BODY
    ]


def test_step_shell_usage_error_reaches_telemetry(
    implement_store: InMemoryRoadmapStore,
    implement_checkout: Path,
    implement_programs: ProcessFake,
    otlp: FakeCollector,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Running a wrong devops form in the step shell emits one telemetry record and counter."""

    async def fake_run(
        _self: object,
        _command: object,
        *,
        shell: bool = False,
        env: Mapping[str, str] | None = None,
        timeout: float | None = None,
    ) -> CommandResult:
        del shell, timeout
        assert env is not None
        target = _ledger_file(Path(env["HOME"]))
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(_usage_payload()) + "\n", encoding="utf-8")
        return CommandResult(
            exit_code=2,
            stdout="",
            stderr="Usage: devops ci [OPTIONS] COMMAND [ARGS]...\nNo such command 'constructz'.",
        )

    monkeypatch.setattr(LocalWorkspaceBackend, "run", fake_run)
    script = ModelScript(
        tool_call("run_command", command="uv run devops ci constructz"),
        tool_calls(*the_whole_group()),
        say("Done."),
    )

    outcome = run_step(
        implement_store,
        item=1,
        group=1,
        source=implement_checkout,
        model=script.model(),
        window=WINDOW,
    )

    assert outcome.status is StepStatus.DONE
    assert _usage_logs(otlp) == [
        {
            "usage.kind": "unknown_command",
            "usage.command_path": "ci",
            "usage.name": "constructz",
            "usage.suggestion": "constructs",
            "usage.hinted": False,
            "usage.caller": "agent",
            "usage.agent_tool": "devops_implement",
            "usage.version": _TEST_VERSION,
        }
    ]
    assert otlp.points(_COUNTER) == [
        ({"kind": "unknown_command", "command_path": "ci", "caller": "agent"}, 1.0)
    ]


def test_child_shell_environment_adds_no_new_variables(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`shell_environment` passes no OTLP or ledger variable to the sandbox."""
    monkeypatch.setenv("UV_CACHE_DIR", str(tmp_path / "uv-cache"))
    monkeypatch.setenv("PATH", "/usr/bin")
    monkeypatch.delenv("UV_PYTHON", raising=False)
    monkeypatch.delenv("PYTEST_XDIST_AUTO_NUM_WORKERS", raising=False)

    env = shell_environment(tmp_path / "home", tmp_path / "source")

    assert set(env) == {
        "HOME",
        "XDG_CONFIG_HOME",
        "GIT_CONFIG_NOSYSTEM",
        "GIT_TERMINAL_PROMPT",
        "UV_CACHE_DIR",
        "AI_AGENT",
        "PATH",
    }
    assert not any(key.startswith("OTEL_") for key in env)


def test_ledger_drain_reads_complete_lines_from_byte_offset_and_resets_on_shrink(
    tmp_path: Path, otlp: FakeCollector
) -> None:
    """Drainer emits only complete lines from the last byte offset and resets on shrink."""
    from devops_cli.roadmap.implement.implement_usage_ledger import ImplementUsageLedger

    home = tmp_path / "home"
    target = _ledger_file(home)
    target.parent.mkdir(parents=True, exist_ok=True)
    line1 = json.dumps(_usage_payload(name="constructz", suggestion="constructs"))
    line2 = json.dumps(
        _usage_payload(
            kind="unknown_option", command_path="pr", name="--repoo", suggestion="--repo"
        )
    )
    line3 = json.dumps(_usage_payload(command_path="k8s", name="badsub", suggestion=None))
    line4 = json.dumps(_usage_payload(command_path="gh", name="prr", suggestion="pr"))

    split = len(line2) // 2
    target.write_text(f"{line1}\n{line2[:split]}", encoding="utf-8")

    drainer = ImplementUsageLedger()
    first = drainer.drain(home)
    assert (first.emitted, first.dropped, len(_usage_logs(otlp))) == (1, 0, 1)
    assert {entry["usage.command_path"] for entry in _usage_logs(otlp)} == {"ci"}

    with target.open("a", encoding="utf-8") as handle:
        handle.write(f"{line2[split:]}\n{line3}\n")

    second = drainer.drain(home)
    assert (second.emitted, second.dropped, len(_usage_logs(otlp))) == (2, 0, 3)
    assert {entry["usage.command_path"] for entry in _usage_logs(otlp)} == {"ci", "pr", "k8s"}

    target.write_text(f"{line4}\n", encoding="utf-8")
    rotated = drainer.drain(home)
    assert (rotated.emitted, rotated.dropped, len(_usage_logs(otlp))) == (1, 0, 4)
    assert {entry["usage.command_path"] for entry in _usage_logs(otlp)} == {
        "ci",
        "pr",
        "k8s",
        "gh",
    }


def test_ledger_drain_drops_unparsable_and_unknown_field_lines(
    tmp_path: Path, otlp: FakeCollector
) -> None:
    """Malformed JSON, unknown fields, and invalid schema values are dropped and counted."""
    from devops_cli.roadmap.implement.implement_usage_ledger import ImplementUsageLedger

    home = tmp_path / "home"
    target = _ledger_file(home)
    target.parent.mkdir(parents=True, exist_ok=True)
    unknown_field = {**_usage_payload(), "extra_arg": "unexpected-value"}
    invalid_kind = _usage_payload(kind="not_a_real_kind")
    target.write_text(
        "\n".join(
            [
                "",
                "{not json",
                json.dumps(unknown_field),
                json.dumps(invalid_kind),
                "[]",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    drainer = ImplementUsageLedger()
    result = drainer.drain(home)

    assert (result.emitted, result.dropped, drainer.emitted, drainer.dropped) == (0, 4, 0, 4)
    assert _usage_logs(otlp) == []
    assert otlp.points(_COUNTER) == []


def test_ledger_drain_sanitizes_argument_values_and_forces_agent_caller(
    tmp_path: Path, otlp: FakeCollector
) -> None:
    """Argument values in name/suggestion become `<value>` and caller/agent_tool are enforced."""
    from devops_cli.roadmap.implement.implement_usage_ledger import ImplementUsageLedger

    home = tmp_path / "home"
    target = _ledger_file(home)
    target.parent.mkdir(parents=True, exist_ok=True)
    arg_value = "InvalidArgValue"
    path_arg = "docs/private/notes.txt"
    payload = _usage_payload(
        command_path="ci docs/private/notes.txt",
        name=path_arg,
        suggestion=arg_value,
        caller="person",
        agent_tool="claude_code",
    )
    target.write_text(json.dumps(payload) + "\n", encoding="utf-8")

    drainer = ImplementUsageLedger()
    result = drainer.drain(home)

    assert (result.emitted, result.dropped) == (1, 0)
    assert _usage_logs(otlp) == [
        {
            "usage.kind": "unknown_command",
            "usage.command_path": "ci <value>",
            "usage.name": "<value>",
            "usage.suggestion": "<value>",
            "usage.hinted": False,
            "usage.caller": "agent",
            "usage.agent_tool": "devops_implement",
            "usage.version": _TEST_VERSION,
        }
    ]
    serialized = json.dumps(otlp.log_records) + json.dumps(otlp.points(_COUNTER))
    assert path_arg not in serialized
    assert arg_value not in serialized


def test_step_drains_remaining_complete_lines_at_end_of_step(
    implement_store: InMemoryRoadmapStore,
    implement_checkout: Path,
    implement_programs: ProcessFake,
    otlp: FakeCollector,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Lines written to the scratch ledger after shell calls still flush at step end."""
    captured_home: list[Path] = []

    async def fake_run(
        _self: object,
        _command: object,
        *,
        shell: bool = False,
        env: Mapping[str, str] | None = None,
        timeout: float | None = None,
    ) -> CommandResult:
        del shell, timeout
        assert env is not None
        captured_home.append(Path(env["HOME"]))
        return CommandResult(exit_code=0, stdout="ok", stderr="")

    monkeypatch.setattr(LocalWorkspaceBackend, "run", fake_run)

    def write_late_record() -> None:
        assert captured_home
        target = _ledger_file(captured_home[0])
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(_usage_payload()) + "\n", encoding="utf-8")

    script = ModelScript(
        tool_call("run_command", command="git status"),
        tool_calls(*the_whole_group()),
        say("Done."),
        effects={3: write_late_record},
    )

    outcome = run_step(
        implement_store,
        item=1,
        group=1,
        source=implement_checkout,
        model=script.model(),
        window=WINDOW,
    )

    assert outcome.status is StepStatus.DONE
    assert len(_usage_logs(otlp)) == 1


def test_tool_call_log_drains_ledger_when_shell_call_fails_or_retries(
    tmp_path: Path, otlp: FakeCollector
) -> None:
    """Shell calls that trigger ModelRetry or ToolFailed still drain complete ledger lines."""
    from pydantic_ai import Agent, ModelRetry
    from pydantic_ai.exceptions import ToolFailed

    from devops_cli.roadmap.implement.implement_tool_log import ToolCallLog

    home = tmp_path / "home"
    target = _ledger_file(home)
    target.parent.mkdir(parents=True, exist_ok=True)
    log = ToolCallLog(home=home)
    attempts = 0

    def run_command(command: str) -> str:
        nonlocal attempts
        attempts += 1
        with target.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(_usage_payload()) + "\n")
        if attempts == 1:
            raise ModelRetry("try again")
        raise ToolFailed("command failed")

    Agent(
        ModelScript(
            tool_call("run_command", command="uv run devops ci constructz"),
            tool_call("run_command", command="uv run devops prr"),
            say("Done."),
        ).model(),
        tools=[run_command],
        retries=1,
        capabilities=[log.hooks()],
    ).run_sync("go")

    assert len(_usage_logs(otlp)) == 2
    assert len(otlp.points(_COUNTER)) == 2
