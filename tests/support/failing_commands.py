"""A command module whose commands end in each way that a command can fail, for the tests of the
record of a failed command (#8408).

A real command can change how it fails, so the tests use these stubs. The app is an `OTelTyper`
app, as each command app of devops-cli is. `refuse` takes an argument, so a test can show that no
record holds the value of an argument. `report` sits in the group `nested`, so its command path has
three words below `devops`.
"""

from __future__ import annotations

import sys

import typer

from devops_cli.core.cli import OTelTyper, new_typer
from devops_cli.exceptions.base import DevOpsCLIError


class RefusedError(DevOpsCLIError):
    """A domain error with an exit status of its own."""


def refuse(token: str) -> None:
    """Raise a domain error whose message holds the argument. The exit seam reports it."""
    raise RefusedError(f"The server refused {token}.", exit_code=7)


def report() -> None:
    """Print the cause of a failure and exit 3, as a command that handles its error does."""
    try:
        raise TimeoutError("the server did not answer")
    except TimeoutError as error:
        typer.echo("The server did not answer.", err=True)
        raise typer.Exit(3) from error


def leave() -> None:
    """Handle an error and end the process with `sys.exit(4)`, which no exit seam wraps."""
    try:
        raise ValueError("the reply is not valid")
    except ValueError:
        sys.exit(4)


def interrupt() -> None:
    """Stop as Ctrl-C stops a command. Typer gives the exit code 130."""
    raise KeyboardInterrupt


def decline() -> None:
    """Stop as a person who declines `typer.confirm(..., abort=True)` stops the command."""
    raise typer.Abort


def crash() -> None:
    """Raise an error that no code handles."""
    raise ValueError("no code handles this error")


def succeed() -> None:
    """End with exit code 0."""
    typer.echo("done")


def _stub_app() -> OTelTyper:
    """The stub group: `refuse`, `leave`, `interrupt`, `decline`, `crash` and `succeed`, and `report` in the
    group `nested`."""
    stub = new_typer()
    stub.command("refuse")(refuse)
    stub.command("leave")(leave)
    stub.command("interrupt")(interrupt)
    stub.command("decline")(decline)
    stub.command("crash")(crash)
    stub.command("succeed")(succeed)
    nested = new_typer()
    nested.command("report")(report)
    nested.command("succeed")(succeed)
    stub.add_typer(nested, name="nested")
    return stub


app = _stub_app()
