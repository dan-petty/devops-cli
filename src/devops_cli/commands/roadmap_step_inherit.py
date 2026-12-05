"""`devops roadmap step inherit`: inherit blocker priorities across blocked-by chains (#5510)."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from devops_cli.core.repo import find_repo_root, get_repo_origin_name
from devops_cli.dry_run import dry_run_class, is_dry_run
from devops_cli.exceptions import DevOpsCLIError
from devops_cli.lang import HELP, MESSAGES
from devops_cli.output import print_error, write_stdout


def _repository(repo: str | None) -> str:
    target = repo or get_repo_origin_name(find_repo_root(Path.cwd()))
    if not target or "/" not in target:
        print_error("Cannot resolve the repository; pass --repo owner/name.")
        raise typer.Exit(1)
    return target


@dry_run_class("request-plan")
def inherit_cmd(
    repo: Annotated[str | None, typer.Option("--repo", "-R", help=HELP.roadmap.repo)] = None,
    confirm: Annotated[
        bool, typer.Option("--confirm", help=HELP.roadmap.step_inherit_confirm)
    ] = False,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help=HELP.roadmap.step_inherit_dry_run)
    ] = False,
) -> None:
    """Propagate inherited priority labels to open blockers across blocked-by links (#5510)."""
    is_preview = dry_run or is_dry_run()
    if dry_run and confirm:
        print_error(MESSAGES.roadmap.plan_modes_exclusive.format(modes="--dry-run and --confirm"))
        raise typer.Exit(1)

    from devops_cli.github.request_scope import request_scope
    from devops_cli.roadmap.job_result import job_lines_to_stderr
    from devops_cli.roadmap.steps.inherit import dry_run_result, run_inherit
    from devops_cli.roadmap.stores.store import (
        get_roadmap_store,
        has_installed_roadmap_store,
    )

    target = _repository(repo)
    if is_preview and not has_installed_roadmap_store():
        write_stdout(dry_run_result(target).to_json() + "\n")
        return

    try:
        with job_lines_to_stderr(), request_scope(repo=target, row="inherit"):
            result = run_inherit(get_roadmap_store(target), repo=target, dry_run=is_preview)
    except DevOpsCLIError as exc:
        print_error(f"Could not evaluate priority inheritance for {target}: {exc}", safe=True)
        raise typer.Exit(1) from exc

    write_stdout(result.to_json() + "\n")
    if result.status == "stopped":
        raise typer.Exit(1)
