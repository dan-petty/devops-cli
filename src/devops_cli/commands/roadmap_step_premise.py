"""`devops roadmap step premise`: triage premise judgment via GitHub API (#5508)."""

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
def premise_cmd(
    repo: Annotated[str | None, typer.Option("--repo", "-R", help=HELP.roadmap.repo)] = None,
    confirm: Annotated[
        bool, typer.Option("--confirm", help=HELP.roadmap.step_premise_confirm)
    ] = False,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help=HELP.roadmap.step_premise_dry_run)
    ] = False,
) -> None:
    """Evaluate premise of due `status/new` items via GitHub API with no git clone (#5508)."""
    is_preview = dry_run or is_dry_run()
    if dry_run and confirm:
        print_error(MESSAGES.roadmap.plan_modes_exclusive.format(modes="--dry-run and --confirm"))
        raise typer.Exit(1)

    from devops_cli.config.settings import load_settings
    from devops_cli.github.request_scope import request_scope
    from devops_cli.roadmap.job_result import job_lines_to_stderr
    from devops_cli.roadmap.steps.premise import dry_run_result, run_premise
    from devops_cli.roadmap.stores.store import (
        get_roadmap_store,
        has_installed_roadmap_store,
    )

    target = _repository(repo)
    mode = load_settings().roadmap.premise.mode
    if is_preview and not has_installed_roadmap_store():
        write_stdout(dry_run_result(target, mode=mode).to_json_lines() + "\n")
        return

    try:
        with job_lines_to_stderr(), request_scope(repo=target, row="premise"):
            summary = run_premise(
                get_roadmap_store(target),
                repo=target,
                mode=mode,
                dry_run=is_preview,
            )
    except DevOpsCLIError as exc:
        print_error(f"Could not evaluate triage premises for {target}: {exc}", safe=True)
        raise typer.Exit(1) from exc

    write_stdout(summary.to_json_lines() + "\n")
