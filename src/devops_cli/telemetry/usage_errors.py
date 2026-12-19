"""The record of a usage error of the CLI: its kind and its names, and no argument value (#4839).

The root group of the CLI (`devops_cli.core.cli.UsageRecordingGroup`) gives each usage error of
Click to `record_usage_error`, and Typer then shows the error as before. Click's own error types
give the kind. Click raises a plain `UsageError` for an unknown command and for an extra argument,
so the group and the command classes of `new_typer` tag those two cases where they occur. The
command classes also mark the command path of a parse error, because the parser raises some
errors with no context, and Click then gives them the context of the parent group. No code
here reads the message of an error, because the message quotes what the caller typed.

One record goes to three sinks: the counter `devops_cli_usage_error_total` with the labels kind,
command_path and caller; the log record `cli_usage_error` on the logger `devops_cli.usage`, which
the OTLP log bridge exports and which no console shows; and one JSON line of the usage-error
ledger under the user data root, unless `telemetry.usage_ledger` is false. The typed name and the
suggestion go only to the log record and the ledger. A word that is not in the form of a CLI name
is recorded as `<value>`.
"""

from __future__ import annotations

import difflib
import logging
import os
import re
import sys
from collections.abc import Iterable
from datetime import UTC, datetime
from enum import StrEnum
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Final, override

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from typer._click.exceptions import (
    BadOptionUsage,
    BadParameter,
    MissingParameter,
    NoSuchOption,
    UsageError,
)

from devops_cli.core.caller import agent_tool, in_mcp_call, runs_in_cluster

LEDGER_NAME: Final = "usage-errors.jsonl"
LOG_BODY: Final = "cli_usage_error"
VALUE_PLACEHOLDER: Final = "<value>"

_LEDGER_MAX_BYTES: Final = 1024 * 1024
_LEDGER_BACKUPS: Final = 3
_PROGRAM: Final = "devops"
_NAME_MAX_LENGTH: Final = 40
# The form of a CLI name: a short option of one character, or lowercase words of letters and
# digits, each of at most 20 characters, joined by `-` or `_`, after an optional `-` or `--`. A
# token, a number or a path does not have this form.
_CLI_NAME: Final = re.compile(r"-[A-Za-z0-9]|(?:--?)?[a-z][a-z0-9]{0,19}(?:[-_][a-z0-9]{1,20})*")
_TAG_ATTRIBUTE: Final = "devops_cli_usage_tag"
_PATH_ATTRIBUTE: Final = "devops_cli_usage_command_path"
_CI_MARKERS: Final = ("CI", "GITHUB_ACTIONS")
USAGE_ERROR_LOGGER: Final = "devops_cli.usage"
_LOGGER: Final = logging.getLogger(USAGE_ERROR_LOGGER)
# The record is an INFO event, and the level of the root logger would drop it.
_LOGGER.setLevel(logging.INFO)
_USAGE_ERROR_COUNT: int = 0
# The record goes on to the handlers of the root logger, such as the OTLP log bridge. With no
# handler of its own, a record would go to `logging.lastResort`, which prints it on stderr.
_LOGGER.addHandler(logging.NullHandler())


def usage_error_sequence() -> int:
    """Return the monotonic count of usage errors recorded in this process (#5179)."""
    return _USAGE_ERROR_COUNT


def reset_usage_error_sequence() -> None:
    """Reset the in-process usage error sequence counter for test isolation (#5179)."""
    global _USAGE_ERROR_COUNT
    _USAGE_ERROR_COUNT = 0


class UsageErrorKind(StrEnum):
    """What the caller typed wrong."""

    UNKNOWN_COMMAND = "unknown_command"
    UNKNOWN_OPTION = "unknown_option"
    MISSING_ARGUMENT = "missing_argument"
    MISSING_OPTION = "missing_option"
    BAD_VALUE = "bad_value"
    OPTION_USAGE = "option_usage"
    EXTRA_ARGUMENT = "extra_argument"
    OTHER = "other"


class UsageCaller(StrEnum):
    """Who ran the command that failed."""

    PERSON = "person"
    AGENT = "agent"
    CI = "ci"
    MCP = "mcp"
    SERVICE = "service"


class UsageErrorRecord(BaseModel):
    """One usage error of the CLI, as the ledger line and the log record hold it."""

    model_config = ConfigDict(frozen=True)

    at: datetime = Field(description="When the error occurred, in UTC")
    kind: UsageErrorKind = Field(description="What the caller typed wrong")
    command_path: str = Field(
        description="The declared names of the command below devops, such as `pr view`"
    )
    name: str | None = Field(
        description=f"The typed command word, the option name or the parameter name, or "
        f"`{VALUE_PLACEHOLDER}` for a word that is not in the form of a CLI name"
    )
    suggestion: str | None = Field(description="The close name that Click suggests")
    hinted: bool = Field(default=False, description="Whether a usage hint was shown")
    caller: UsageCaller = Field(description="Who ran the command")
    agent_tool: str | None = Field(description="The agent tool that ran the command")
    version: str = Field(description="The version of devops-cli")


def tag_unknown_command(error: UsageError, typed: str, choices: Iterable[str]) -> None:
    """Mark the error of an unknown command word with the typed word and the close match that
    Typer's suggestion also takes from `difflib`."""
    matches = difflib.get_close_matches(typed, list(choices))
    _tag(error, UsageErrorKind.UNKNOWN_COMMAND, typed, matches[0] if matches else None)


def tag_parse_error(error: UsageError, command_path: str) -> None:
    """Mark an error of the parse of a command with the command path of that command, and a
    plain `UsageError` there as an argument that the command does not take. The first mark of
    the path stays: it is the one of the command that parsed."""
    if getattr(error, _PATH_ATTRIBUTE, None) is None:
        setattr(error, _PATH_ATTRIBUTE, command_path)
    if type(error) is UsageError:
        _tag(error, UsageErrorKind.EXTRA_ARGUMENT, None, None)


def _tag(error: UsageError, kind: UsageErrorKind, name: str | None, suggestion: str | None) -> None:
    setattr(error, _TAG_ATTRIBUTE, (kind, name, suggestion))


def ledger_path() -> Path:
    """The usage-error ledger: `usage-errors.jsonl` under the user data root."""
    from devops_cli.core.repo import user_data_root

    return user_data_root() / LEDGER_NAME


def classify_usage_error(error: UsageError) -> tuple[UsageErrorKind, str | None, str | None]:
    """Return `(kind, raw_name, suggestion)` extracted from Click/Typer metadata on `error`."""
    return _classified(error)


def usage_error_record(error: UsageError, *, hinted: bool = False) -> UsageErrorRecord:
    """The record of `error`: its kind, its names and its caller, and no argument value."""
    from devops_cli import __version__

    kind, name, suggestion = _classified(error)
    tool = agent_tool()
    return UsageErrorRecord(
        at=datetime.now(UTC).replace(microsecond=0),
        kind=kind,
        command_path=_command_path(error),
        name=_cli_name(name),
        suggestion=_cli_name(suggestion),
        hinted=hinted,
        caller=_caller(tool),
        agent_tool=tool,
        version=__version__,
    )


def emit_usage_record(record: UsageErrorRecord, *, flush: bool = True) -> None:
    """Emit one usage-error counter point and structured log record (#4839, #5453)."""
    from devops_cli.telemetry.instruments import USAGE_ERROR_TOTAL, emit
    from devops_cli.telemetry.tracer import flush_tracer

    emit(
        USAGE_ERROR_TOTAL,
        1.0,
        {
            "kind": record.kind.value,
            "command_path": record.command_path,
            "caller": record.caller.value,
        },
    )
    fields = record.model_dump(mode="json", exclude={"at"})
    _LOGGER.info(LOG_BODY, extra={f"usage.{key}": value for key, value in fields.items()})
    if flush:
        flush_tracer()


def record_usage_error(error: UsageError, *, hinted: bool = False) -> None:
    """Count `error`, log it, add it to the ledger, and flush buffered metrics before exit (#5220).

    Flushing keeps `devops_cli_usage_error_total` exported even on root-level usage errors that
    exit with code 2 before a command span opens, without shutting down the meter provider. A ledger
    that cannot be written gives one warning, and the error goes on to Typer as before.
    """
    global _USAGE_ERROR_COUNT
    from devops_cli.telemetry.tracer import flush_tracer

    _USAGE_ERROR_COUNT += 1
    record = usage_error_record(error, hinted=hinted)
    emit_usage_record(record, flush=False)
    if _ledger_on():
        _add_to_ledger(record)
    flush_tracer()


def _classified(error: UsageError) -> tuple[UsageErrorKind, str | None, str | None]:
    """The kind, the name and the suggestion of `error`, from its tag or from its type."""
    tag: tuple[UsageErrorKind, str | None, str | None] | None = getattr(error, _TAG_ATTRIBUTE, None)
    if tag is not None:
        return tag
    match error:
        case NoSuchOption():
            return UsageErrorKind.UNKNOWN_OPTION, error.option_name, _first(error.possibilities)
        case MissingParameter() if _param_type(error) == "argument":
            return UsageErrorKind.MISSING_ARGUMENT, _param_name(error), None
        case MissingParameter():
            return UsageErrorKind.MISSING_OPTION, _param_name(error), None
        case BadParameter():
            return UsageErrorKind.BAD_VALUE, _param_name(error), None
        case BadOptionUsage():
            return UsageErrorKind.OPTION_USAGE, error.option_name, None
        case _:
            return UsageErrorKind.OTHER, None, None


def _first(names: Iterable[str] | None) -> str | None:
    return next(iter(names or ()), None)


def _param_type(error: MissingParameter) -> str | None:
    return error.param.param_type_name if error.param is not None else error.param_type


def _param_name(error: BadParameter) -> str | None:
    return error.param.name if error.param is not None else None


def _command_path(error: UsageError) -> str:
    """The command path of the command that failed, below the program name: declared names
    only. The mark of the parse comes first, then the context of `error`."""
    path: str | None = getattr(error, _PATH_ATTRIBUTE, None)
    if path is None:
        path = error.ctx.command_path if error.ctx is not None else ""
    words = path.split()
    return " ".join(words[1:] if words[:1] == [_PROGRAM] else words)


def sanitize_cli_name(word: str | None) -> str | None:
    """Return `word` when it has the form of a CLI name and holds no secret, else `<value>`."""
    return _cli_name(word)


def _cli_name(word: str | None) -> str | None:
    """`word` when it has the form of a CLI name and the secret mask leaves it as it is, else
    `<value>`."""
    if not word:
        return None
    from devops_cli.security.sanitizer import mask_secrets

    if len(word) <= _NAME_MAX_LENGTH and _CLI_NAME.fullmatch(word) and mask_secrets(word) == word:
        return word
    return VALUE_PLACEHOLDER


def usage_caller() -> UsageCaller:
    """Return the caller classification (`person`, `agent`, `service`, `ci`, or `mcp`) for this CLI call."""
    return _caller(agent_tool())


def record_help_request(command_path: str) -> None:
    """Increment `devops_cli_help_requests_total` for one CLI help invocation (#5450)."""
    from devops_cli.telemetry.instruments import HELP_REQUESTS_TOTAL, emit
    from devops_cli.telemetry.tracer import flush_tracer

    words = command_path.split()
    rel_path = " ".join(words[1:] if words[:1] == [_PROGRAM] else words)
    emit(HELP_REQUESTS_TOTAL, 1.0, {"command_path": rel_path, "caller": usage_caller().value})
    flush_tracer()


def _caller(tool: str | None) -> UsageCaller:
    if in_mcp_call():
        return UsageCaller.MCP
    if tool is not None:
        return UsageCaller.AGENT
    # A pod of the Service, and each child process that inherits its environment (#10633).
    if runs_in_cluster():
        return UsageCaller.SERVICE
    if any(os.environ.get(marker) for marker in _CI_MARKERS):
        return UsageCaller.CI
    return UsageCaller.PERSON


def _ledger_on() -> bool:
    """Whether `telemetry.usage_ledger` is on. Settings that cannot load can be the ones that turn
    the ledger off, so the ledger then stays off, as export does (#956)."""
    from devops_cli.config.settings import load_settings
    from devops_cli.exceptions.base import DevOpsCLIError

    try:
        return load_settings().telemetry.usage_ledger
    except DevOpsCLIError, ValidationError:
        return False


class _LedgerFile(RotatingFileHandler):
    """The rotating file of the ledger. A write error goes to the caller of `handle`, in place of
    the traceback that `logging` prints for a handler error."""

    @override
    def handleError(self, record: logging.LogRecord) -> None:
        error = sys.exception()
        if error is not None:
            raise error


def _add_to_ledger(record: UsageErrorRecord) -> None:
    """Append `record` to the ledger as one JSON line: 1 MiB a file, and 3 older files."""
    path = ledger_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        ledger = _LedgerFile(
            path,
            maxBytes=_LEDGER_MAX_BYTES,
            backupCount=_LEDGER_BACKUPS,
            encoding="utf-8",
            delay=True,
        )
        try:
            ledger.handle(logging.makeLogRecord({"msg": record.model_dump_json()}))
        finally:
            ledger.close()
    except OSError as exc:
        from devops_cli.lang import MESSAGES
        from devops_cli.output import print_warning

        print_warning(
            MESSAGES.telemetry.usage_ledger_unwritable.format(path=path, reason=exc.strerror),
            safe=True,
        )


__all__ = [
    "LEDGER_NAME",
    "LOG_BODY",
    "VALUE_PLACEHOLDER",
    "UsageCaller",
    "UsageErrorKind",
    "UsageErrorRecord",
    "classify_usage_error",
    "emit_usage_record",
    "ledger_path",
    "record_help_request",
    "record_usage_error",
    "reset_usage_error_sequence",
    "sanitize_cli_name",
    "tag_parse_error",
    "tag_unknown_command",
    "usage_caller",
    "usage_error_record",
    "usage_error_sequence",
]
