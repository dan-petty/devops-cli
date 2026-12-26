"""The dispatcher logs the timing and the exception type of a command, and never its arguments."""

from __future__ import annotations

import logging
import sys

from devops_cli.ai.mcp.dispatcher import SubprocessDispatcher
from devops_cli.config.constants import CONST_DEVOPS_CLI_ENTRY_MODULE
from tests.support.fakes.process import ProcessAnswer, ProcessFake

_ENTRY_ARGV = [sys.executable, "-P", "-W", "ignore", "-m", CONST_DEVOPS_CLI_ENTRY_MODULE]
_SECRET = "ghp_" + "A1b2C3d4E5f6G7h8I9j0"  # built in two parts, so no scanner reads a token literal


def _warnings(caplog: logging.LogCaptureFixture) -> list[str]:
    """The messages of the warning records that the dispatcher wrote."""
    return [rec.getMessage() for rec in caplog.records if rec.levelno == logging.WARNING]


def test_no_dispatch_argument_reaches_a_log_record(
    process_fake: ProcessFake, caplog: logging.LogCaptureFixture
) -> None:
    """The dispatcher runs arbitrary `devops` command lines, and some carry a credential.

    `logger.debug("In-process dispatch %s ...", sub_args)` wrote the argument list
    verbatim, so `gh secret set NAME <token>` put that token in the log in clear text.
    CodeQL reported it as three high-severity `py/clear-text-logging-sensitive-data`
    alerts and they blocked the v0.2.22 release. Masking the values first made it worse --
    the sanitizer is not a barrier CodeQL recognises, so three alerts became six -- so
    nothing derived from the command reaches a record at all.
    """
    with caplog.at_level(logging.DEBUG):
        SubprocessDispatcher().dispatch(["devops", "workspace", "-h", "--token", _SECRET])

    assert _SECRET not in caplog.text


def test_the_dispatch_record_still_reports_its_duration(
    process_fake: ProcessFake, caplog: logging.LogCaptureFixture
) -> None:
    """A record stripped of everything is not hygiene; the timing is why it exists."""
    with caplog.at_level(logging.DEBUG):
        SubprocessDispatcher().dispatch(["devops", "workspace", "-h"])

    assert "Dispatch finished in" in caplog.text


def test_a_timeout_logs_one_warning_with_the_command_path_and_the_class(
    process_fake: ProcessFake, caplog: logging.LogCaptureFixture
) -> None:
    """Which kind of failure occurred is the diagnostic that survives dropping the data."""
    process_fake.answer(_ENTRY_ARGV, ProcessAnswer(delay=1.0))

    with caplog.at_level(logging.WARNING):
        code, _ = SubprocessDispatcher().dispatch(
            ["devops", "gh", "issue", "comment", "1", "--body", "private-text"], timeout=0.1
        )

    assert (code, _warnings(caplog)) == (
        124,
        ["Dispatch of devops gh issue comment timed out after 0.10s: TimeoutExpired"],
    )
    assert "private-text" not in caplog.text


def test_a_start_failure_logs_one_warning_with_the_command_path_and_the_class(
    process_fake: ProcessFake, caplog: logging.LogCaptureFixture
) -> None:
    """The message of an error can hold a value of the call, so no record holds it."""
    process_fake.answer(
        _ENTRY_ARGV, ProcessAnswer(side_effect=OSError(7, f"too long for {_SECRET}"))
    )

    with caplog.at_level(logging.WARNING):
        code, _ = SubprocessDispatcher().dispatch(["devops", "gh", "pr", "view"])

    assert (code, _warnings(caplog)) == (
        1,
        ["Dispatch of devops gh pr view could not start: OSError"],
    )
    assert _SECRET not in caplog.text
