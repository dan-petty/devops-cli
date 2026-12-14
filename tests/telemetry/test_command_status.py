"""The status of a command on the two command instruments, and the caller and version labels
(#9220).

A check that finds a blocker, a pending check or a draft exits with a verdict code, and a usage
error of Typer exits with 2. Neither is a command error. The command instruments record the
status `ok`, `verdict`, `usage` or `error`, the caller of the process and, on the command total,
the release of the running build. Click gives `main.py` only the exit code, so the status crosses
that boundary in a `ContextVar` of `core/cli.py`.

The stub commands of `tests/support/command_status_commands.py` raise each exit. A case that
names two processes changes the environment and clears the cache of `caller_label()`, because the
label reads the environment once for a process.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import TYPE_CHECKING, Any

import pytest

from devops_cli import __version__
from devops_cli.telemetry.exporter import OtlpSignal
from devops_cli.telemetry.instruments import COMMAND_TOTAL, SUBCOMMAND_DURATION
from tests.support.fakes.otlp import FakeCollector, metric_points, plain_attributes

if TYPE_CHECKING:
    from collections.abc import Callable

_STUB = "tests.support.command_status_commands:app"


@contextmanager
def _registered_as_stub(module_app: str) -> Iterator[None]:
    """Register the command module `module_app` on the root app as `stub` while the block runs."""
    from devops_cli.main import app

    app.add_typer(module_app, name="stub")
    try:
        yield
    finally:
        app.registered_commands = [c for c in app.registered_commands if c.name != "stub"]


@pytest.fixture
def status_commands() -> Iterator[None]:
    """Register the stub command module (`tests/support/command_status_commands.py`) on the root
    app as `stub`."""
    with _registered_as_stub(_STUB):
        yield


def _caller() -> str:
    """The caller that the command metrics label the process with."""
    from devops_cli.telemetry.instruments import caller_label

    return caller_label()


def _points(collector: FakeCollector, name: str) -> list[tuple[dict[str, Any], float]]:
    """Each point of the metric `name` that the collector received."""
    return metric_points(collector.payloads(OtlpSignal.METRICS), name)


def _labels(points: list[tuple[dict[str, Any], float]]) -> list[dict[str, Any]]:
    """The labels of each point."""
    return [labels for labels, _value in points]


@pytest.mark.usefixtures("status_commands")
def test_a_verdict_exit_records_the_status_verdict(
    cli: Callable[..., Any], otlp: FakeCollector
) -> None:
    """A command that raises `VerdictExit(2)` records `status="verdict"` on both instruments and
    exits 2 (#9220)."""
    result = cli("stub", "verdict")

    assert (
        result.exit_code,
        _points(otlp, COMMAND_TOTAL.name),
        _labels(_points(otlp, SUBCOMMAND_DURATION.name)),
    ) == (
        2,
        [
            (
                {
                    "command": "stub",
                    "status": "verdict",
                    "caller": _caller(),
                    "version": __version__,
                },
                1.0,
            )
        ],
        [
            {
                "command": "stub",
                "sub_command": "stub verdict",
                "status": "verdict",
                "caller": _caller(),
            }
        ],
    )


@pytest.mark.usefixtures("status_commands")
def test_a_usage_error_records_the_status_usage(
    cli: Callable[..., Any], otlp: FakeCollector
) -> None:
    """A Typer usage error records `status="usage"` on both instruments (#9220)."""
    result = cli("stub", "usage")

    assert (
        result.exit_code,
        [labels["status"] for labels in _labels(_points(otlp, COMMAND_TOTAL.name))],
        [labels["status"] for labels in _labels(_points(otlp, SUBCOMMAND_DURATION.name))],
    ) == (2, ["usage"], ["usage"])


@pytest.mark.usefixtures("status_commands")
def test_an_exit_one_with_no_verdict_records_the_status_error(
    cli: Callable[..., Any], otlp: FakeCollector
) -> None:
    """A command that exits 1 with no verdict and no usage error records `status="error"` on both
    instruments (#9220)."""
    result = cli("stub", "failure")

    assert (
        result.exit_code,
        [labels["status"] for labels in _labels(_points(otlp, COMMAND_TOTAL.name))],
        [labels["status"] for labels in _labels(_points(otlp, SUBCOMMAND_DURATION.name))],
    ) == (1, ["error"], ["error"])


def test_two_processes_with_one_instance_name_two_callers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Two processes with the same `service.instance.id` record two series that differ in
    `caller`, one as a person and one as an agent, so the two callers of one Job stay apart
    (#9220)."""
    from devops_cli.telemetry.instruments import caller_label, emit
    from devops_cli.telemetry.sigterm_export import command_labels
    from devops_cli.telemetry.tracer import get_tracer, install_exporter, remove_exporter
    from tests.support.agent_markers import agent_marker_names

    monkeypatch.delenv("OTEL_SERVICE_NAME", raising=False)
    monkeypatch.setenv("OTEL_RESOURCE_ATTRIBUTES", "service.instance.id=devops-cli-job")
    points: list[tuple[dict[str, Any], float]] = []
    try:
        for markers in ({}, {"AI_AGENT": "claude-code_2.1.0_agent"}):
            for name in agent_marker_names():
                monkeypatch.delenv(name, raising=False)
            for name, value in markers.items():
                monkeypatch.setenv(name, value)
            # Each process reads the caller once, and builds its own tracer of the one instance.
            caller_label.cache_clear()
            collector = FakeCollector()
            install_exporter(collector)
            emit(COMMAND_TOTAL, 1.0, command_labels("stub", "ok"))
            get_tracer().flush()
            points.extend(_points(collector, COMMAND_TOTAL.name))
    finally:
        remove_exporter()
        caller_label.cache_clear()

    assert (
        [(labels["caller"], labels["version"]) for labels, _value in points],
        len({tuple(sorted(labels.items())) for labels, _value in points}),
    ) == ([("person", __version__), ("agent", __version__)], 2)


def test_the_command_total_carries_the_version_and_the_resource_no_service_version(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A command total of a build holds its `version`, and the metric Resource holds no
    `service.version`: two Resources of one `service.instance.id` would split one Prometheus
    series (#4697, #9220)."""
    from devops_cli.telemetry.instruments import emit
    from devops_cli.telemetry.sigterm_export import command_labels
    from devops_cli.telemetry.tracer import get_tracer, install_exporter, remove_exporter

    monkeypatch.delenv("OTEL_SERVICE_NAME", raising=False)
    monkeypatch.setenv(
        "OTEL_RESOURCE_ATTRIBUTES",
        "service.instance.id=devops-cli-job,service.version=0.0.1-test",
    )
    collector = FakeCollector()
    install_exporter(collector)
    try:
        emit(COMMAND_TOTAL, 1.0, command_labels("stub", "ok"))
        get_tracer().flush()
    finally:
        remove_exporter()

    (payload,) = collector.payloads(OtlpSignal.METRICS)
    resource = plain_attributes(payload["resourceMetrics"][0]["resource"]["attributes"])
    ((point, _value),) = _points(collector, COMMAND_TOTAL.name)
    assert (point["version"], resource.get("service.version"), resource["service.instance.id"]) == (
        __version__,
        None,
        "devops-cli-job",
    )
