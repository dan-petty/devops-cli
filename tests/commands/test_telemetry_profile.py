"""Tests for OpenTelemetry trace waterfall visualizer and profiling CLI."""

from __future__ import annotations

import json
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

import httpx2
import pytest
from typer.testing import CliRunner

from devops_cli.commands import telemetry
from devops_cli.commands.telemetry import app
from devops_cli.lang import MESSAGES
from devops_cli.telemetry.tracer import (
    build_span_waterfall_tree,
    clear_span_buffer,
    get_recent_spans,
    get_trace_spans,
    trace_span,
)
from tests.support.fakes.clock import ClockFake
from tests.support.fakes.http import WebFake
from tests.support.fakes.process import ProcessAnswer, ProcessFake

if TYPE_CHECKING:
    from tests.support.fakes.otlp import FakeCollector

runner = CliRunner()


def test_build_span_waterfall_tree_structure() -> None:
    """Verify conversion of raw span dicts into hierarchy with correct offsets and depths."""
    clear_span_buffer()
    spans = [
        {
            "traceId": "trace123",
            "spanId": "root_span",
            "name": "cli.root",
            "startTimeUnixNano": "1000000000",
            "endTimeUnixNano": "2000000000",
            "status": {"code": "STATUS_CODE_OK"},
            "attributes": [{"key": "service.name", "value": {"stringValue": "devops-cli"}}],
        },
        {
            "traceId": "trace123",
            "spanId": "child_span",
            "parentSpanId": "root_span",
            "name": "child.database",
            "startTimeUnixNano": "1200000000",
            "endTimeUnixNano": "1600000000",
            "status": {"code": "STATUS_CODE_OK"},
            "attributes": [{"key": "db.system", "value": {"stringValue": "sqlite"}}],
        },
    ]

    tree = build_span_waterfall_tree(spans)
    assert len(tree) == 1
    root = tree[0]
    assert root.name == "cli.root"
    assert root.depth == 0
    assert root.relative_offset_pct == 0.0
    assert root.relative_duration_pct == 100.0
    assert len(root.children) == 1

    child = root.children[0]
    assert child.name == "child.database"
    assert child.depth == 1
    assert child.relative_offset_pct == 20.0  # (1.2 - 1.0) / 1.0 * 100
    assert child.relative_duration_pct == 40.0  # (1.6 - 1.2) / 1.0 * 100
    assert child.attributes.get("db.system") == "sqlite"


def test_span_recording_buffer(tracer: object) -> None:
    """Verify that completed spans are captured in the in-memory ring buffer."""
    clear_span_buffer()
    with trace_span("test.buffer.span", attributes={"test.key": "val123"}):
        pass

    spans = get_recent_spans()
    assert len(spans) >= 1
    assert any(s.get("name") == "test.buffer.span" for s in spans)

    trace_spans = get_trace_spans(None)
    assert len(trace_spans) >= 1


def test_telemetry_profile_dry_run() -> None:
    """Verify dry-run execution of telemetry profile command."""
    result = runner.invoke(app, ["profile", "--dry-run"])
    assert result.exit_code == 0
    assert "api/traces" in result.output or "Planned" in result.output


_TRACE = "0af7651916cd43dd8448eb211c80319c"


def _span(
    span_id: str, name: str, parent: str | None, start_ms: int, end_ms: int
) -> dict[str, object]:
    span: dict[str, object] = {
        "traceId": _TRACE,
        "spanId": span_id,
        "name": name,
        "startTimeUnixNano": start_ms * 1_000_000,
        "endTimeUnixNano": end_ms * 1_000_000,
    }
    if parent:
        span["parentSpanId"] = parent
    return span


def _tempo_payload(spans: list[dict[str, Any]]) -> dict[str, Any]:
    raw_spans = []
    for s in spans:
        raw_span = {
            "traceId": s.get("traceId", _TRACE),
            "spanId": s["spanId"],
            "name": s["name"],
            "startTimeUnixNano": str(s["startTimeUnixNano"]),
            "endTimeUnixNano": str(s["endTimeUnixNano"]),
            "status": {"code": "STATUS_CODE_OK"},
        }
        if "parentSpanId" in s:
            raw_span["parentSpanId"] = s["parentSpanId"]
        raw_spans.append(raw_span)
    return {"batches": [{"scopeSpans": [{"spans": raw_spans}]}]}


@pytest.fixture
def no_poll_wait(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(telemetry, "DEFAULT_TELEMETRY_PROFILE_POLL_SECONDS", 0.0)
    monkeypatch.setattr(telemetry, "DEFAULT_TELEMETRY_PROFILE_POLL_INTERVAL_SECONDS", 0.0)


_PROFILE_SPANS = ("cli.telemetry-profile-cmd", "cli.telemetry")


def _refusal_errors(otlp: FakeCollector) -> list[tuple[str, Any, Any]]:
    """The `error.type` and `error.message` of the command span and of its group span."""
    spans = {span.name: span for span in otlp.spans}
    return [
        (
            name,
            spans[name].attributes.get("error.type"),
            spans[name].attributes.get("error.message"),
        )
        for name in _PROFILE_SPANS
    ]


@pytest.mark.parametrize(
    ("args", "tempo_url", "tempo_holds", "error", "exit_code", "message"),
    [
        (
            ["telemetry", "profile", "ls"],
            "http://localhost:3200",
            None,
            "ConfigurationError",
            1,
            MESSAGES.telemetry.profile_devops_only,
        ),
        (
            ["telemetry", "profile"],
            "http://localhost:3200",
            None,
            "ValidationError",
            2,
            "Pass a command to profile, or --trace-id to show a trace already in Tempo.",
        ),
        (
            ["telemetry", "profile", "--trace-id", _TRACE],
            None,
            None,
            "ConfigurationError",
            1,
            "No Tempo URL configured. Run: devops config set tempo.url <url>",
        ),
        (
            ["telemetry", "profile", "--trace-id", _TRACE],
            "http://localhost:3200",
            [],
            "TelemetryError",
            1,
            f"No spans for trace {_TRACE} reached Tempo at http://localhost:3200 within 0s; "
            "check the collector and Tempo are running.",
        ),
    ],
    ids=["not-a-devops-command", "no-command-and-no-trace", "no-tempo-url", "tempo-holds-no-span"],
)
def test_the_span_of_each_profile_refusal_names_the_error(
    args: list[str],
    tempo_url: str | None,
    tempo_holds: list[dict[str, Any]] | None,
    error: str,
    exit_code: int,
    message: str,
    cli: Callable[..., Any],
    config: Callable[..., Path],
    web: WebFake,
    otlp: FakeCollector,
    no_poll_wait: None,
) -> None:
    """A refusal that the command printed and exited with no cause gave the spans of the command
    and of its group the `error.type` `_OTHER` and no `error.message` (#9474). The command raises
    the error, and the exit seam records its class and its masked message."""
    config(telemetry={"enabled": True}, tempo={"url": tempo_url})
    if tempo_holds is not None:
        web.respond("GET", f"{tempo_url}/api/v2/traces/{_TRACE}", 200, _tempo_payload(tempo_holds))

    result = cli(*args)

    assert (result.exit_code, message in result.output) == (exit_code, True)
    assert _refusal_errors(otlp) == [
        ("cli.telemetry-profile-cmd", error, message),
        ("cli.telemetry", error, None),
    ]


def test_profile_without_a_command_or_trace_exits_with_usage() -> None:
    """There is no sample trace to fall back on."""
    result = runner.invoke(app, ["profile"])
    assert (result.exit_code, "--trace-id" in result.output) == (2, True)


def test_profile_refuses_a_command_when_telemetry_export_is_off(
    config: Callable[..., Path], process_fake: ProcessFake
) -> None:
    from devops_cli.telemetry.tracer import reset_tracer

    config(telemetry={"enabled": False})
    reset_tracer()
    result = runner.invoke(app, ["profile", "devops version"])
    assert (result.exit_code, process_fake.calls, "export is off" in result.output) == (1, [], True)


@pytest.mark.parametrize(
    "command",
    ["bash -c true", "/usr/local/bin/devops version", "env devops version", "devops 'version", " "],
)
def test_profile_refuses_anything_but_a_devops_command(
    command: str, config: Callable[..., Path], process_fake: ProcessFake, no_poll_wait: None
) -> None:
    """`profile` split any command line with `shlex` and ran it with the full environment.

    Reached through the MCP tool, that let a prompt-injected agent run any program with every
    credential in reach (#980). A command line whose first word is not `devops`, or that does
    not split, is refused before a process starts.
    """
    from devops_cli.telemetry.tracer import reset_tracer

    config(telemetry={"enabled": True})
    reset_tracer()
    result = runner.invoke(app, ["profile", command])
    assert (
        result.exit_code,
        process_fake.calls,
        "only a devops-cli command" in result.output,
    ) == (1, [], True)


def test_profile_runs_a_devops_command_through_the_entry_point(
    config: Callable[..., Path], process_fake: ProcessFake, web: WebFake, no_poll_wait: None
) -> None:
    """`devops` names the entry point this interpreter runs, not whatever is first on PATH.

    `-P` keeps the working directory off `sys.path`, as it is for the `devops` script.
    """
    import sys

    from devops_cli.telemetry.tracer import reset_tracer

    config(telemetry={"enabled": True})
    reset_tracer()
    process_fake.answer(["devops", ...], ProcessAnswer(returncode=0))
    span = _span("a1", "telemetry.profile", None, 0, 10)
    web.serve(
        lambda req: (
            httpx2.Response(200, json=_tempo_payload([span]))
            if "/api/v2/traces/" in str(req.url)
            else None
        )
    )

    result = runner.invoke(app, ["profile", "devops version"])
    assert (
        result.exit_code,
        list(process_fake.calls[0].argv),
        process_fake.calls[0].isolate_env,
    ) == (0, [sys.executable, "-P", "-m", "devops_cli.entry", "version"], False)


@pytest.mark.live("python")
def test_profile_child_imports_nothing_from_the_working_directory(tmp_path: Path) -> None:
    """`python -m` put the working directory first on the child's `sys.path`.

    Profiling from a checkout holding a `token.py` ran that file, with the full environment, in
    place of the standard library module devops-cli imports, where the `devops` script runs
    devops-cli (#980). The child's interpreter and flags, started from such a directory, import
    the standard library module. The whole child takes seconds to start, so only the part before
    `-m` runs here.
    """
    from devops_cli.commands.telemetry import _devops_entry_argv

    (tmp_path / "token.py").write_text("raise SystemExit(99)\n", encoding="utf-8")
    argv = _devops_entry_argv("devops version")
    proc = subprocess.run(
        [*argv[: argv.index("-m")], "-c", "import token"],
        cwd=tmp_path,
        capture_output=True,
        check=False,
        timeout=10,
    )
    assert (proc.returncode, proc.stderr) == (0, b"")


def test_profile_shows_the_child_spans_tempo_recorded(
    config: Callable[..., Path], process_fake: ProcessFake, web: WebFake, no_poll_wait: None
) -> None:
    """The child's spans come back from Tempo under the trace the profile span handed it."""
    from devops_cli.telemetry.tracer import reset_tracer

    config(telemetry={"enabled": True})
    reset_tracer()
    process_fake.answer(["devops", ...], ProcessAnswer(returncode=0))
    spans = [
        _span("a1", "telemetry.profile", None, 0, 40),
        _span("b2", "subprocess.devops", "a1", 1, 39),
        _span("c3", "child.k8s.contexts", "b2", 5, 30),
    ]
    web.serve(
        lambda req: (
            httpx2.Response(200, json=_tempo_payload(spans))
            if "/api/v2/traces/" in str(req.url)
            else None
        )
    )

    result = runner.invoke(app, ["profile", "devops k8s contexts"])
    assert (
        result.exit_code,
        "child.k8s.contexts" in result.output,
        process_fake.calls[0].isolate_env,
    ) == (0, True, False)


def test_profile_output_follows_what_tempo_holds(web: WebFake, no_poll_wait: None) -> None:
    """Different spans in Tempo give a different waterfall for the same trace."""
    first = [_span("a1", "first.span", None, 0, 10)]
    second = [_span("a1", "second.span", None, 0, 10)]

    web.respond("GET", f"http://localhost:3200/api/v2/traces/{_TRACE}", 200, _tempo_payload(first))
    before = runner.invoke(app, ["profile", "--trace-id", _TRACE])

    web.respond("GET", f"http://localhost:3200/api/v2/traces/{_TRACE}", 200, _tempo_payload(second))
    after = runner.invoke(app, ["profile", "--trace-id", _TRACE])

    assert (
        "first.span" in before.output,
        "second.span" in after.output,
        "first.span" in after.output,
    ) == (True, True, False)


def test_profile_waits_until_the_trace_stops_growing(web: WebFake, clock: ClockFake) -> None:
    """Spans reach Tempo asynchronously, so a half-exported trace is read again."""
    from devops_cli.commands.telemetry import _read_trace_from_tempo

    parent = _span("a1", "parent", None, 0, 10)
    child = _span("b2", "child", "a1", 1, 9)
    sequence = [
        _tempo_payload([]),
        _tempo_payload([parent]),
        _tempo_payload([parent, child]),
        _tempo_payload([parent, child]),
    ]
    it = iter(sequence)

    web.serve(
        lambda req: (
            httpx2.Response(200, json=next(it)) if "/api/v2/traces/" in str(req.url) else None
        )
    )

    spans = _read_trace_from_tempo(_TRACE, "http://localhost:3200")
    assert [s["name"] for s in spans] == ["parent", "child"]


def test_profile_exits_non_zero_when_tempo_has_no_spans(web: WebFake, no_poll_wait: None) -> None:
    web.respond("GET", f"http://localhost:3200/api/v2/traces/{_TRACE}", 200, _tempo_payload([]))
    result = runner.invoke(app, ["profile", "--trace-id", _TRACE])
    assert (result.exit_code, "check the collector" in result.output) == (1, True)


def test_profile_json_output(web: WebFake, no_poll_wait: None) -> None:
    spans = [_span("a1", "root", None, 0, 20), _span("b2", "leaf", "a1", 2, 18)]
    web.respond("GET", f"http://localhost:3200/api/v2/traces/{_TRACE}", 200, _tempo_payload(spans))
    result = runner.invoke(app, ["profile", "--trace-id", _TRACE, "--json"])
    data = json.loads(result.output)
    assert (result.exit_code, data["trace_id"], data["span_count"]) == (0, _TRACE, 2)
