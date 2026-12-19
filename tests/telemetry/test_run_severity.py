"""The `severity` label of the command total, the tool call counter and the job counter (#10631).

`Severity` tells a clean end, an end with a warning, a failure that the code designed for and an
exception that no code expected apart, beside the status, outcome and result that stay as they are.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

import pytest

from devops_cli.telemetry.exporter import OtlpSignal
from devops_cli.telemetry.instruments import COMMAND_TOTAL
from devops_cli.telemetry.logging_bridge import counted_warnings
from devops_cli.telemetry.severity import SEVERITY_LABEL, Severity
from tests.support.fakes.otlp import FakeCollector, metric_points
from tests.support.run_stub_commands import registered_as_stub

if TYPE_CHECKING:
    from collections.abc import Callable

_STUB = "tests.support.command_status_commands:app"


def test_the_four_severities_are_a_closed_set() -> None:
    assert [s.value for s in Severity] == ["ok", "warning", "handled_error", "unhandled_error"]
    assert SEVERITY_LABEL == "severity"


def test_the_handler_counts_a_warning_and_not_the_error_of_a_failed_command() -> None:
    log = logging.getLogger("tests.severity")
    with counted_warnings() as count:
        log.info("A note.")
        log.warning("The first.")
        log.warning("The second.")
        log.error("The command failed.")
        seen = count()
    assert seen == 2


def test_a_run_counts_only_its_own_warnings() -> None:
    log = logging.getLogger("tests.severity")
    log.warning("Outside of a run.")
    with counted_warnings() as outer:
        log.warning("Outer.")
        with counted_warnings() as inner:
            log.warning("Inner.")
            inner_count = inner()
        outer_count = outer()
    assert (inner_count, outer_count) == (1, 1)


def _severities(otlp: FakeCollector) -> list[Any]:
    points = metric_points(otlp.payloads(OtlpSignal.METRICS), COMMAND_TOTAL.name)
    return [(labels["status"], labels.get(SEVERITY_LABEL)) for labels, _value in points]


@pytest.mark.parametrize(
    ("args", "expected"),
    [
        (("fine",), ("ok", "ok")),
        (("warns",), ("ok", "warning")),
        (("verdict",), ("verdict", "ok")),
        (("usage",), ("usage", "handled_error")),
        (("failure",), ("error", "handled_error")),
        (("designed",), ("error", "handled_error")),
        (("crash",), ("error", "unhandled_error")),
    ],
)
def test_each_command_path_records_its_severity(
    args: tuple[str, ...], expected: tuple[str, str], cli: Callable[..., Any], otlp: FakeCollector
) -> None:
    with registered_as_stub(_STUB):
        cli("stub", *args)

    assert _severities(otlp) == [expected]


def test_a_terminated_command_is_a_handled_error() -> None:
    from devops_cli.telemetry.sigterm_export import command_labels

    assert command_labels("stub", "terminated", Severity.HANDLED_ERROR)[SEVERITY_LABEL] == (
        "handled_error"
    )
