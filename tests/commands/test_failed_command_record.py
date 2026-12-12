"""The one log record of a failed command: its command path, its exit code and the class of its
error, with the trace of its command span (#8408).

A command that reports its own failure gives an INFO record, which the log export keeps. An
exception that no command handles gives an ERROR record with its traceback. No record holds the
value of an argument.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

import pytest

from devops_cli.config.constants import CONST_COMMAND_RESULT_LOGGER
from tests.support.failing_commands import GITHUB_TOKEN
from tests.support.fakes.otlp import plain_attributes
from tests.support.fakes.process import ProcessAnswer

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

    from tests.support.fakes.otlp import ExportedSpan, FakeCollector
    from tests.support.fakes.process import ProcessFake

_STUB = "tests.support.failing_commands:app"
_TOKEN = "FAKE-token-8408"
_FIELDS = ("cli.command", "cli.command_path", "cli.exit_code", "error.type", "code.function")


@pytest.fixture
def stub_commands() -> Iterator[None]:
    """Register the stub command module (`tests/support/failing_commands.py`) on the root app as
    `stub`."""
    from devops_cli.main import app

    app.add_typer(_STUB, name="stub")
    try:
        yield
    finally:
        app.registered_commands = [c for c in app.registered_commands if c.name != "stub"]


def _records(otlp: FakeCollector) -> list[dict[str, Any]]:
    """Each exported record of the command result logger."""
    return [
        record
        for record in otlp.log_records
        if plain_attributes(record["attributes"]).get("log.logger") == CONST_COMMAND_RESULT_LOGGER
    ]


def _delegate_records(otlp: FakeCollector) -> list[dict[str, Any]]:
    """Each exported record that `_delegate` writes, on any logger."""
    return [
        record
        for record in otlp.log_records
        if plain_attributes(record["attributes"]).get("code.function") == "_delegate"
    ]


def _summary(record: dict[str, Any]) -> tuple[str, str, dict[str, Any]]:
    """The severity, the body and the command fields of a record."""
    attributes = plain_attributes(record["attributes"])
    return (
        record["severityText"],
        record["body"]["stringValue"],
        {key: attributes.get(key) for key in _FIELDS},
    )


def _trace_of(otlp: FakeCollector, span_name: str) -> str:
    """The trace id of the one exported span with the name `span_name`."""
    (span,) = [span for span in otlp.spans if span.name == span_name]
    return span.trace_id


def test_a_failed_pass_through_leaves_one_info_record_that_names_its_sub_command(
    cli: Callable[..., Any], gh_edge: ProcessFake, otlp: FakeCollector
) -> None:
    """`devops gh issue view` of a missing issue ends with the exit code of `gh`. The record names
    `gh issue view`, not only the group, and holds no issue number."""
    gh_edge.answer(
        ["gh", "issue", "view"],
        ProcessAnswer(returncode=1, stderr="GraphQL: Could not resolve to an issue.\n"),
    )

    result = cli("gh", "issue", "view", "999999999")

    records = _records(otlp)
    assert (result.exit_code, [_summary(record) for record in records]) == (
        1,
        [
            (
                "INFO",
                "Command 'devops gh issue view' failed with exit code 1 (_OTHER)",
                {
                    "cli.command": "gh",
                    "cli.command_path": "devops gh issue view",
                    "cli.exit_code": "1",
                    "error.type": "_OTHER",
                    "code.function": "_delegate",
                },
            )
        ],
    )
    assert records[0]["traceId"] == _trace_of(otlp, "cli.gh")
    assert "999999999" not in json.dumps(records)


@pytest.mark.usefixtures("stub_commands")
@pytest.mark.parametrize(
    ("args", "exit_code", "path", "error"),
    [
        (["refuse", _TOKEN], 7, "devops stub refuse", "RefusedError"),
        (["nested", "report"], 3, "devops stub nested report", "TimeoutError"),
        (["leave"], 4, "devops stub leave", "ValueError"),
        (["interrupt"], 130, "devops stub interrupt", "KeyboardInterrupt"),
        (["decline"], 1, "devops stub decline", "Abort"),
    ],
    ids=[
        "devops-error",
        "exit-from-a-handled-error",
        "sys-exit-from-a-handled-error",
        "interrupt",
        "declined-prompt",
    ],
)
def test_a_reported_failure_leaves_one_info_record_with_the_class_of_its_error(
    cli: Callable[..., Any],
    otlp: FakeCollector,
    args: list[str],
    exit_code: int,
    path: str,
    error: str,
) -> None:
    """A `DevOpsCLIError` gives its own class. An exit raised from a handled error, or
    `sys.exit` while the command handles an error, gives the class of that error. An interrupt
    gives `KeyboardInterrupt`, and a declined prompt gives `Abort`, with no traceback (#8410)."""
    result = cli("stub", *args)

    records = _records(otlp)
    assert (result.exit_code, [_summary(record) for record in records]) == (
        exit_code,
        [
            (
                "INFO",
                f"Command '{path}' failed with exit code {exit_code} ({error})",
                {
                    "cli.command": "stub",
                    "cli.command_path": path,
                    "cli.exit_code": str(exit_code),
                    "error.type": error,
                    "code.function": "_delegate",
                },
            )
        ],
    )
    assert records[0]["traceId"] == _trace_of(otlp, "cli.stub")
    assert _TOKEN not in json.dumps(records)


def _command_spans(otlp: FakeCollector, leaf: str) -> tuple[ExportedSpan, ExportedSpan]:
    """The exported span of the command `leaf` and the span of its group `cli.stub`."""
    spans = {span.name: span for span in otlp.spans}
    return spans[f"cli.{leaf}"], spans["cli.stub"]


@pytest.mark.usefixtures("stub_commands")
def test_an_exit_from_an_error_gives_the_command_spans_its_class_and_masked_message(
    cli: Callable[..., Any], otlp: FakeCollector
) -> None:
    """An exit raised from an error gives the span of the command the class of that error and its
    masked message in `error.message`, and no `cli.error`. The span of the group gets the class.
    No exported span holds the token of the message (#9324)."""
    result = cli("stub", "leak")

    leaf, group = _command_spans(otlp, "leak")
    exported = json.dumps(
        [(span.attributes, span.status_message, span.events) for span in otlp.spans]
    )
    masked = "The server refused the token <masked-github-token>."
    assert (
        result.exit_code,
        leaf.attributes.get("error.type"),
        leaf.attributes.get("error.message"),
        "cli.error" in leaf.attributes,
        [name for name, value in leaf.attributes.items() if value == masked],
        leaf.status_message,
        group.attributes.get("error.type"),
        GITHUB_TOKEN in exported,
    ) == (
        1,
        "ValueError",
        masked,
        False,
        ["error.message", "otel.status_description"],
        masked,
        "ValueError",
        False,
    )


@pytest.mark.usefixtures("stub_commands")
def test_an_exit_with_no_error_gives_the_command_spans_no_message(
    cli: Callable[..., Any], otlp: FakeCollector
) -> None:
    """An exit with no error gives the spans of the command and its group the `error.type`
    `_OTHER`, and no `error.message` or `cli.error` that holds only the exit code (#9281)."""
    result = cli("stub", "bare")

    leaf, group = _command_spans(otlp, "bare")
    assert (
        result.exit_code,
        [
            (
                span.attributes.get("error.type"),
                span.attributes.get("error.message"),
                span.attributes.get("cli.error"),
            )
            for span in (leaf, group)
        ],
    ) == (1, [("_OTHER", None, None), ("_OTHER", None, None)])


@pytest.mark.usefixtures("stub_commands")
def test_an_unhandled_exception_leaves_one_error_record_with_its_traceback(
    cli: Callable[..., Any], otlp: FakeCollector
) -> None:
    result = cli("stub", "crash")

    records = _records(otlp)
    attributes = plain_attributes(records[0]["attributes"]) if records else {}
    assert (
        result.exit_code,
        [_summary(record) for record in records],
        attributes.get("exception.type"),
        "exception.stacktrace" in attributes,
    ) == (
        1,
        [
            (
                "ERROR",
                "Command 'devops stub crash' failed with exit code 1 (ValueError)",
                {
                    "cli.command": "stub",
                    "cli.command_path": "devops stub crash",
                    "cli.exit_code": "1",
                    "error.type": "ValueError",
                    "code.function": "_delegate",
                },
            )
        ],
        "ValueError",
        True,
    )


@pytest.mark.usefixtures("stub_commands")
@pytest.mark.parametrize(
    ("args", "exit_code"),
    [(["succeed"], 0), (["nested", "succeed"], 0), (["refuse"], 2)],
    ids=["success", "nested-success", "usage-error"],
)
def test_a_command_that_succeeds_or_stops_on_a_usage_error_leaves_no_command_record(
    cli: Callable[..., Any], otlp: FakeCollector, args: list[str], exit_code: int
) -> None:
    """A usage error keeps its own record, `cli_usage_error`, so the command adds none, on the
    result logger or on another logger."""
    result = cli("stub", *args)

    assert (result.exit_code, _records(otlp), _delegate_records(otlp)) == (exit_code, [], [])
