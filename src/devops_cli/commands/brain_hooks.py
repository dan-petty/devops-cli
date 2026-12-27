"""The `devops brain hooks` command group: `install` writes the plugin that adds the brain digest to
the sessions of Kilo (#11861).

The scaffold writes the hooks of Claude Code and Antigravity to the files of a project. Kilo runs
code at the start of a session only from a plugin, so the plugin is one file in the config folder of
the user, and no repository holds it. The first line of the file says that this command wrote it.
Kilo loads each file of the folder, so the command changes no config file of Kilo.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Final

import typer
from platformdirs import user_config_path

from devops_cli.commands.roadmap_shared import _refuse
from devops_cli.core.cli import new_typer
from devops_cli.core.templating import render_template
from devops_cli.dry_run import dry_run_class, is_dry_run, render_dry_run_result
from devops_cli.lang import HELP
from devops_cli.output import write_stdout, write_text_file

_TEMPLATE: Final = "kilo_brain_digest.js.j2"
_FOREIGN: Final = "{file} stays, because this command did not write it. Move it, then try again."
_NO_CHANGE: Final = "{file}: nothing to change."
_WROTE: Final = (
    "{file}: written. A Kilo that runs now loads it after a restart. At that start, Kilo installs "
    "its package @kilocode/plugin next to it."
)
_REMOVED: Final = "{file}: removed. A Kilo that runs now keeps the plugin until a restart."

app = new_typer(help=HELP.brain.hooks_app, no_args_is_help=True)


class PluginHarness(StrEnum):
    """The harnesses that take the digest from a plugin of the user."""

    KILO = "kilo"


@app.callback()
def _group() -> None:
    """Keep `install` a subcommand, because Typer runs the only command of a group as the group."""


@app.command("install", help=HELP.brain.hooks_install)
@dry_run_class("no-external-request")
def install_cmd(
    harness: Annotated[PluginHarness, typer.Option("--harness", help=HELP.brain.hooks_harness)],
    uninstall: Annotated[
        bool, typer.Option("--uninstall", help=HELP.brain.hooks_uninstall)
    ] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.brain.hooks_dry_run)] = False,
) -> None:
    """Write or remove the digest plugin of a harness."""
    file = user_config_path(harness.value) / "plugins" / "devops-brain-digest.js"
    text = render_template(_TEMPLATE)
    try:
        found = file.read_bytes() if file.exists() else None
        if found is not None and found.partition(b"\n")[0] != text.partition("\n")[0].encode():
            _refuse(_FOREIGN.format(file=file))
        if found == (None if uninstall else text.encode()):
            write_stdout(f"{_NO_CHANGE.format(file=file)}\n")
            return
        if dry_run or is_dry_run():
            action = "remove the plugin" if uninstall else "write the plugin"
            render_dry_run_result(command="brain hooks install", action=action, target=str(file))
            return
        if uninstall:
            file.unlink()
        else:
            write_text_file(file, text, mode=0o644)
    except OSError as exc:
        _refuse(f"{file}: {exc.strerror}")
    write_stdout(f"{(_REMOVED if uninstall else _WROTE).format(file=file)}\n")


__all__ = ["app"]
