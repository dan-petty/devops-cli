"""`devops roadmap step task`: the plan and agent steps of the task job, with no write (#10748, #10746)."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Annotated

import typer

from devops_cli.core.repo import find_repo_root, get_repo_origin_name
from devops_cli.dry_run import dry_run_class, is_dry_run
from devops_cli.exceptions import DevOpsCLIError
from devops_cli.lang import HELP
from devops_cli.output import print_error, write_stdout

if TYPE_CHECKING:
    from collections.abc import Callable

    from devops_cli.roadmap.stores.store import Item
    from devops_cli.roadmap.task_agent import TaskRun


@dry_run_class("no-external-request")
def task_cmd(
    repo: Annotated[str | None, typer.Option("--repo", "-R", help=HELP.roadmap.repo)] = None,
    item: Annotated[int | None, typer.Option("--item", help=HELP.roadmap.step_task_item)] = None,
) -> None:
    """Pick the item. In the mode `on`, run the read-only agent and end with its result; else end
    `planned`. No write (#10748, #10746)."""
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
            result = run_task(
                get_roadmap_store(target),
                target,
                mode=mode,
                item=item,
                agent=_agent_of(find_repo_root(Path.cwd()), target) if mode == "on" else None,
            )
    except DevOpsCLIError as exc:
        print_error(f"Could not run the task step for {target}: {exc}", safe=True)
        raise typer.Exit(1) from exc
    write_stdout(result.to_json() + "\n")


def _agent_of(source: Path, repo: str) -> Callable[[Item], TaskRun]:
    """The agent run of one item of `repo` on the checkout at `source`, with the limits of
    `roadmap.task` and the GitHub read tools of `repo` and `service.repos`."""
    from devops_cli.ai.client.factory import get_task_model
    from devops_cli.config.commands import BIN_GIT
    from devops_cli.config.settings import load_settings
    from devops_cli.core.process import run_subprocess
    from devops_cli.github.session import get_github_session
    from devops_cli.roadmap.task_agent import run_task_agent
    from devops_cli.roadmap.task_github import TaskGitHubTools

    def run(chosen: Item) -> TaskRun:
        code = run_subprocess(
            [BIN_GIT, "-C", str(source), "rev-parse", "HEAD"], quiet=True, timeout=30
        )
        if code.returncode != 0 or not code.stdout.strip():
            raise DevOpsCLIError(f"Could not read the HEAD commit of {source}.")
        settings = load_settings()
        limits = settings.roadmap.task
        return run_task_agent(
            model=get_task_model("task"),
            number=chosen.number,
            title=chosen.title,
            body=chosen.body,
            source=source,
            sha=code.stdout.strip(),
            token_budget=limits.token_budget,
            time_limit_minutes=limits.time_limit_minutes,
            fetch=True,
            github=TaskGitHubTools(
                get_github_session(),
                repo=repo,
                allowed=settings.service.repos,
                max_chars=limits.read_max_chars,
            ),
        )

    return run
