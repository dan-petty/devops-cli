"""How well one command, tool call or service job ended, as a metric label (#10631).

The module holds the name of the label and its closed set of values, and nothing else, so the
SIGTERM handler and the start of a command can import it without the weight of `semconv`.
"""

from __future__ import annotations

from enum import StrEnum

# The name of the label on `devops_cli_command_total`, `devops_cli_roadmap_tool_calls_total` and
# `devops_cli_service_jobs_total`. The status, outcome and result labels keep their meaning.
SEVERITY_LABEL = "severity"


class Severity(StrEnum):
    """How well one command, tool call or service job ended, beside its own status, outcome or
    result.

    `ok` is a clean end. `warning` is an end that logged a record at WARNING. `handled_error` is a
    failure that the code designed for: a usage error, an exit that the command printed itself, a
    `DevOpsCLIError`, a refusal or a stop. `unhandled_error` is an exception that no code expected.
    """

    OK = "ok"
    WARNING = "warning"
    HANDLED_ERROR = "handled_error"
    UNHANDLED_ERROR = "unhandled_error"


def run_severity(*, handled: bool | None = None, warnings: int = 0) -> Severity:
    """The severity of a run: `handled_error` when `handled` is true, `unhandled_error` when it is
    false, and for a run that did not fail (`handled` is None) `warning` when it logged `warnings`
    records at WARNING, else `ok`."""
    if handled is not None:
        return Severity.HANDLED_ERROR if handled else Severity.UNHANDLED_ERROR
    return Severity.WARNING if warnings else Severity.OK
