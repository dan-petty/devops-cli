"""`devops roadmap halt`: the halt of a GitHub App installation in `valkey-roadmap` (#4563).

A refusal of the identity halts each round of the installation, in each pod, with the key
`roadmap:v1:halt:<installation>`, which has no TTL. The command shows the reason of the halt.
`--clear` deletes the key only with `--confirm`, so the rounds start again only after a reviewed
step. `--dry-run` prints the Valkey command of the write that `--clear --confirm` makes, or of
the read, and sends none.
"""

from __future__ import annotations

from typing import Annotated

import typer

from devops_cli.dry_run import dry_run_class, is_dry_run
from devops_cli.lang import HELP, MESSAGES
from devops_cli.output import print_info, print_success, write_stdout


def _installation(option: int | None) -> str:
    """The installation of `--installation`, else of `service.github_app.installation_id`."""
    if option is not None:
        return str(option)
    from devops_cli.config.settings import load_settings

    configured = load_settings().service.github_app.installation_id
    if configured is None:
        raise typer.BadParameter(
            MESSAGES.roadmap.halt_no_installation, param_hint="'--installation'"
        )
    return str(configured)


@dry_run_class("request-plan")
def halt_cmd(
    installation: Annotated[
        int | None, typer.Option("--installation", help=HELP.roadmap.halt_installation)
    ] = None,
    clear: Annotated[bool, typer.Option("--clear", help=HELP.roadmap.halt_clear)] = False,
    confirm: Annotated[bool, typer.Option("--confirm", help=HELP.roadmap.halt_confirm)] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.roadmap.halt_dry_run)] = False,
) -> None:
    """Show the halt of an installation, and delete it with `--clear --confirm`."""
    from devops_cli.roadmap.shared_state import SharedState, shared_state_client

    target = _installation(installation)
    texts = MESSAGES.roadmap
    key = SharedState.halt_key_of(target)
    if dry_run or is_dry_run():
        write_stdout(f"DEL {key}\n" if clear else f"GET {key}\n")
        return
    state = SharedState(shared_state_client(), target)
    if clear and confirm:
        if state.clear_halt():
            print_success(texts.halt_cleared.format(key=key, installation=target))
        else:
            print_info(texts.halt_none.format(key=key, installation=target))
        return
    record = state.halt_record()
    if record is None:
        print_info(texts.halt_none.format(key=key, installation=target))
    else:
        write_stdout(texts.halt_shown.format(key=key, installation=target, record=record) + "\n")
    if clear:
        print_info(texts.halt_clear_plan.format(key=key))


__all__ = ["halt_cmd"]
