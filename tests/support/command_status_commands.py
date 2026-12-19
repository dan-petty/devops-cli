"""A command module with one command for each status of the command metrics, for the cases of
#9220.

`verdict` raises the verdict exit that `pr monitor` and `pr checks` raise for a check result,
`usage` raises a usage error of Typer, and `failure` exits 1 with no verdict and no usage error.
Each command imports the class of the change in its body, so the module imports on the base tree
and a replay of a case fails when the command runs and not at collection.
"""

from __future__ import annotations

import typer

from devops_cli.core.cli import OTelTyper, new_typer


def verdict() -> None:
    """Exit with the verdict code 2, as `pr monitor` does for a blocker."""
    from devops_cli.core.cli import VerdictExit

    raise VerdictExit(2)


def usage() -> None:
    """Raise a usage error of Typer, as a command does for a value that it refuses."""
    raise typer.BadParameter("The value is not accepted.")


def failure() -> None:
    """Exit with the code 1, with no verdict exit and no usage error."""
    raise typer.Exit(1)


def fine() -> None:
    """End with the exit code 0 and log nothing."""


def warns() -> None:
    """End with the exit code 0 after a record at WARNING (#10631)."""
    import logging

    logging.getLogger("tests.command_status").warning("The cache is cold.")


def designed() -> None:
    """Raise a `DevOpsCLIError`, a failure that the code designed for (#10631)."""
    from devops_cli.exceptions import ValidationError

    raise ValidationError("The value is not valid.")


def crash() -> None:
    """Raise an exception that no code expected (#10631)."""
    raise RuntimeError("The command broke.")


def _group_callback() -> None:
    """Hold the stub app a group. Typer gives an app of one command and no callback as that
    command alone, and `_delegate` would then find no command to dispatch."""


def _stub_app() -> OTelTyper:
    """The stub group: `verdict`, `usage` and `failure`."""
    stub = new_typer()
    stub.callback()(_group_callback)
    stub.command("verdict")(verdict)
    stub.command("usage")(usage)
    stub.command("failure")(failure)
    stub.command("fine")(fine)
    stub.command("warns")(warns)
    stub.command("designed")(designed)
    stub.command("crash")(crash)
    return stub


app = _stub_app()
