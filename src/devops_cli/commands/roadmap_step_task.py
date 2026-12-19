"""`devops roadmap step task`: step 1 of the task job, with no agent and no write (#10748)."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from devops_cli.core.repo import find_repo_root, get_repo_origin_name
from devops_cli.dry_run import dry_run_class, is_dry_run
from devops_cli.exceptions import DevOpsCLIError
from devops_cli.lang import HELP
from devops_cli.output import print_error, write_stdout


@dry_run_class("no-external-request")
def task_cmd(
    repo: Annotated[str | None, typer.Option("--repo", "-R", help=HELP.roadmap.repo)] = None,
    item: Annotated[int | None, typer.Option("--item", help=HELP.roadmap.step_task_item)] = None,
) -> None:
    """End with the result `planned`: no model call and no write (#10748)."""
    from devops_cli.config.settings import load_settings
    from devops_cli.github.request_scope import request_scope
    from devops_cli.roadmap.job_result import job_lines_to_stderr
    from devops_cli.roadmap.steps.task import TaskResult, run_task
    from devops_cli.roadmap.stores.store import get_roadmap_store

    target = repo or get_repo_origin_name(find_repo_root(Path.cwd()))
    if not target or "/" not in target:
        print_error("Cannot resolve the repository; pass --repo owner/name.")
        raise typer.Exit(1)
    mode = load_settings().roadmap.task.mode
    if is_dry_run():
        # A dry run reads nothing: it names the item that the caller gives, or none.
        write_stdout(TaskResult(repo=target, mode=mode, item=item).to_json() + "\n")
        return
    try:
        with job_lines_to_stderr(), request_scope(repo=target, row="task"):
            result = run_task(get_roadmap_store(target), target, mode=mode, item=item)
    except DevOpsCLIError as exc:
        print_error(f"Could not run the task step for {target}: {exc}", safe=True)
        raise typer.Exit(1) from exc
    write_stdout(result.to_json() + "\n")
