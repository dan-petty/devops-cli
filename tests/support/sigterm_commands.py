"""A command module whose one command a SIGTERM ends in the middle, for the exit that a signal
records (#9219).

The handler of the process runs between two bytecodes of the command, so no command can watch it
from inside its own code. `terminate` runs that handler with the default action before it, as the
SIGTERM that ends the process does, and then returns 0. `RECORDED` holds what
`command_exit_recorded()` said before and after the handler took the record, so a test can show
that the handler recorded this command once and that the normal exit then adds no second count.

`command_exit_recorded` does not exist before this change, so `terminate` imports it inside its
body. The module then imports on the base tree, and a replay of the case fails when the command
runs and not at collection.
"""

from __future__ import annotations

import signal

from devops_cli.core.cli import OTelTyper, new_typer

RECORDED: list[bool] = []
"""What `command_exit_recorded()` said before and after the handler took the record."""


def terminate() -> None:
    """Run the SIGTERM handler with the default action before it, as a signal that ends the
    process does, and then return 0."""
    from devops_cli.telemetry.sigterm_export import SigtermExport, command_exit_recorded

    RECORDED.append(command_exit_recorded())
    SigtermExport(previous=signal.SIG_DFL)(signal.SIGTERM, None)
    RECORDED.append(command_exit_recorded())


def _group_callback() -> None:
    """Hold the stub app a group. Typer gives an app of one command and no callback as that
    command alone, and `_delegate` would then find no command to dispatch."""


def _stub_app() -> OTelTyper:
    """The stub group: `terminate`."""
    stub = new_typer()
    stub.callback()(_group_callback)
    stub.command("terminate")(terminate)
    return stub


app = _stub_app()
