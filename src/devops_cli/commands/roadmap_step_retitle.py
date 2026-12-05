"""`devops roadmap step retitle`: check open items for title and issue-form rule faults (#5507)."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from devops_cli.core.repo import find_repo_root, get_repo_origin_name
from devops_cli.dry_run import dry_run_class, is_dry_run
from devops_cli.exceptions import DevOpsCLIError
from devops_cli.lang import HELP
from devops_cli.output import print_error, write_stdout


def _repository(repo: str | None) -> str:
    """`--repo`, or the origin of the checkout, which reads no network."""
    target = repo or get_repo_origin_name(find_repo_root(Path.cwd()))
    if not target or "/" not in target:
        print_error("Cannot resolve the repository; pass --repo owner/name.")
        raise typer.Exit(1)
    return target


@dry_run_class("request-plan")
def retitle_step_cmd(
    repo: Annotated[str | None, typer.Option("--repo", "-R", help=HELP.roadmap.repo)] = None,
    item: Annotated[
        int | None, typer.Option("--item", min=1, help=HELP.roadmap.step_retitle_item)
    ] = None,
    limit: Annotated[
        int | None, typer.Option("--limit", min=1, help=HELP.roadmap.step_retitle_limit)
    ] = None,
    confirm: Annotated[
        bool, typer.Option("--confirm", help=HELP.roadmap.step_retitle_confirm)
    ] = False,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help=HELP.roadmap.step_retitle_dry_run)
    ] = False,
) -> None:
    """Check open items for title-length, title-type, and required-section faults (#5507)."""
    from devops_cli.roadmap.steps.retitle import dry_run_result, run_retitle_step

    target = _repository(repo)
    if dry_run or is_dry_run() or not confirm:
        write_stdout(dry_run_result(target).to_json() + "\n")
        return

    from devops_cli.roadmap.job_result import job_lines_to_stderr
    from devops_cli.roadmap.stores.store import get_roadmap_store

    try:
        with job_lines_to_stderr():
            report = run_retitle_step(
                get_roadmap_store(target), repo=target, item_number=item, limit=limit
            )
    except (DevOpsCLIError, RuntimeError, ValueError, OSError) as exc:
        print_error(f"Could not run retitle step for {target}: {exc}", safe=True)
        exit_code = exc.exit_code if isinstance(exc, DevOpsCLIError) else 1
        raise typer.Exit(exit_code) from exc

    write_stdout(report.to_json() + "\n")
