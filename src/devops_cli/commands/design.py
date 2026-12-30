"""Write the built CSS of the design base for another repository (docs/DESIGN.md, #10917)."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from devops_cli.core.cli import new_typer
from devops_cli.design.export import (
    changed_export_files,
    export_css,
    export_files,
    export_paths,
)
from devops_cli.design.hosted import HostedService
from devops_cli.dry_run import is_dry_run
from devops_cli.dry_run.decorator import dry_run_class
from devops_cli.lang import HELP, MESSAGES
from devops_cli.output import print_error, print_info, print_success
from devops_cli.telemetry import trace_span

app = new_typer(help=HELP.design.app, no_args_is_help=True)


@app.callback()
def design() -> None:
    """Keep `devops design` a group: with one command and no callback, Typer runs the command as
    the group itself."""


@app.command("export", help=HELP.design.export)
@dry_run_class("no-external-request")
@trace_span("design.export")
def export(
    out: Annotated[Path, typer.Option("--out", help=HELP.design.export_out)],
    check: Annotated[bool, typer.Option("--check", help=HELP.design.export_check)] = False,
    service: Annotated[
        HostedService | None, typer.Option("--service", help=HELP.design.export_service)
    ] = None,
) -> None:
    """Write the files of the design base or the stylesheet of one hosted service to a directory,
    or compare a directory with the package data."""
    if check:
        changed = changed_export_files(out, service)
        option = "" if service is None else f" --service {service}"
        for name in changed:
            print_error(
                MESSAGES.design.export_differs.format(path=out / name, option=option), prefix=False
            )
        if changed:
            raise typer.Exit(1)
        files = export_files(service)
        current = (
            MESSAGES.design.export_current.format(count=len(files), path=out)
            if service is None
            else MESSAGES.design.export_service_current.format(path=out / files[0])
        )
        print_success(current, prefix=False)
        return
    if is_dry_run():
        for path in export_paths(out, service):
            print_info(MESSAGES.design.export_would_write.format(path=path), prefix=False)
        return
    for path in export_css(out, service):
        print_success(MESSAGES.design.export_wrote.format(path=path), prefix=False)
