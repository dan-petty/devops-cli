"""`devops roadmap step intake`: run batch or scoped triage intake in one pod (#4567)."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from devops_cli.config.defaults import DEFAULT_ROADMAP_INTAKE_LIMIT
from devops_cli.core.repo import find_repo_root, get_repo_origin_name
from devops_cli.dry_run import dry_run_class, is_dry_run
from devops_cli.exceptions import DevOpsCLIError
from devops_cli.exceptions.ai import ModelGatewayUnreachableError
from devops_cli.exceptions.git import GitHubRateLimitError
from devops_cli.lang import HELP
from devops_cli.output import print_error, write_stdout

_TRANSIENT_EXIT_CODE = 75


def _repository(repo: str | None) -> str:
    """`--repo`, or the origin of the checkout, which reads no network."""
    target = repo or get_repo_origin_name(find_repo_root(Path.cwd()))
    if not target or "/" not in target:
        print_error("Cannot resolve the repository; pass --repo owner/name.")
        raise typer.Exit(1)
    return target


def _exit_code_for_error(exc: Exception) -> int:
    if isinstance(
        exc,
        (
            GitHubRateLimitError,
            ModelGatewayUnreachableError,
            ConnectionError,
            TimeoutError,
        ),
    ):
        return _TRANSIENT_EXIT_CODE
    if isinstance(exc, DevOpsCLIError):
        return exc.exit_code
    return 1


@dry_run_class("request-plan")
def intake_step_cmd(
    repo: Annotated[str | None, typer.Option("--repo", "-R", help=HELP.roadmap.repo)] = None,
    item: Annotated[
        int | None, typer.Option("--item", min=1, help=HELP.roadmap.step_intake_item)
    ] = None,
    limit: Annotated[
        int, typer.Option("--limit", min=1, help=HELP.roadmap.step_intake_limit)
    ] = DEFAULT_ROADMAP_INTAKE_LIMIT,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help=HELP.roadmap.step_intake_dry_run)
    ] = False,
) -> None:
    """Run batch or scoped roadmap intake with no git clone (#4567)."""
    from devops_cli.github.request_scope import request_scope
    from devops_cli.roadmap.job_result import job_lines_to_stderr
    from devops_cli.roadmap.steps.intake import dry_run_result, run_intake_step
    from devops_cli.roadmap.stores.listing_snapshot import intake_listing
    from devops_cli.roadmap.stores.store import get_roadmap_store

    target = _repository(repo)
    if dry_run or is_dry_run():
        write_stdout(dry_run_result(target, item=item).to_json() + "\n")
        return

    try:
        with job_lines_to_stderr(), request_scope(repo=target, row="intake"):
            report = run_intake_step(
                get_roadmap_store(target, listing=intake_listing()),
                repo=target,
                item_number=item,
                limit=limit,
            )
    except (DevOpsCLIError, RuntimeError, ValueError, OSError) as exc:
        print_error(f"Could not run intake step for {target}: {exc}", safe=True)
        raise typer.Exit(_exit_code_for_error(exc)) from exc

    write_stdout(report.to_json() + "\n")
