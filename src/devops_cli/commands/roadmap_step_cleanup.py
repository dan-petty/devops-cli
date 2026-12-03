"""`devops roadmap step cleanup`: delete the branches that no unit of work holds (#5026).

The command prints one JSON result line and exits 0. It exits 1 when a write failed or a read
failed, and 75 (`EX_TEMPFAIL`) on the first SIGTERM, so the next round runs the cleanup again. A
dry run makes no request and writes nothing. Without `--confirm` the command reads and prints its
plan.
"""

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
    """`--repo`, or the origin of the checkout, which reads no network."""
    target = repo or get_repo_origin_name(find_repo_root(Path.cwd()))
    if not target or "/" not in target:
        print_error("Cannot resolve the repository; pass --repo owner/name.")
        raise typer.Exit(1)
    return target


@dry_run_class("request-plan")
def cleanup_cmd(
    repo: Annotated[str | None, typer.Option("--repo", "-R", help=HELP.roadmap.repo)] = None,
    confirm: Annotated[
        bool, typer.Option("--confirm", help=HELP.roadmap.step_cleanup_confirm)
    ] = False,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help=HELP.roadmap.step_cleanup_dry_run)
    ] = False,
) -> None:
    """Delete the orphan, rejected and App-only branches, and judge closed plans (#5026)."""
    from devops_cli.roadmap.steps.cleanup import dry_run_result, run_cleanup

    target = _repository(repo)
    if dry_run or is_dry_run():
        write_stdout(dry_run_result(target).to_json() + "\n")
        return

    from devops_cli.github.request_scope import request_scope
    from devops_cli.roadmap.attempt_kill import AttemptKill, AttemptKilled, sigterm_raises
    from devops_cli.roadmap.job_result import job_lines_to_stderr
    from devops_cli.roadmap.stores.store import get_roadmap_store

    try:
        with sigterm_raises(), job_lines_to_stderr(), request_scope(repo=target, row="cleanup"):
            result = run_cleanup(
                get_roadmap_store(target),
                repo=target,
                source=find_repo_root(Path.cwd()),
                confirm=confirm,
            )
    except DevOpsCLIError as exc:
        print_error(f"Could not clean up {target}: {exc}", safe=True)
        raise typer.Exit(1) from exc
    except AttemptKilled:
        print_error(MESSAGES.roadmap.cleanup_sigterm)
        raise typer.Exit(AttemptKilled(AttemptKill.EVICTED).exit_status) from None
    write_stdout(result.to_json() + "\n")
