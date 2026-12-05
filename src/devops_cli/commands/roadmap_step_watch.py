"""`devops roadmap step watch`: read one pull request once and print its verdict (#5021, #8502)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

import typer

from devops_cli.core.repo import find_repo_root, get_repo_origin_name
from devops_cli.dry_run import dry_run_class, is_dry_run
from devops_cli.exceptions import DevOpsCLIError
from devops_cli.lang import HELP
from devops_cli.output import print_error, write_stdout
from devops_cli.roadmap.failure import FailureClass


def _repository(repo: str | None) -> str:
    """`--repo`, or the origin of the checkout, which reads no network."""
    target = repo or get_repo_origin_name(find_repo_root(Path.cwd()))
    if not target or "/" not in target:
        print_error("Cannot resolve the repository; pass --repo owner/name.")
        raise typer.Exit(1)
    return target


@dry_run_class("request-plan")
def watch_cmd(
    repo: Annotated[str | None, typer.Option("--repo", "-R", help=HELP.roadmap.repo)] = None,
    pull: Annotated[
        int | None, typer.Option("--pull", "-p", min=1, help=HELP.roadmap.step_watch_pull)
    ] = None,
    head: Annotated[str | None, typer.Option("--head", help=HELP.roadmap.step_watch_head)] = None,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help=HELP.roadmap.step_watch_dry_run)
    ] = False,
) -> None:
    """Read the state and the checks of a pull request once and print the verdict (#5021)."""
    if pull is None:
        print_error("Pass --pull <number>.")
        raise typer.Exit(1)
    if dry_run or is_dry_run():
        target = _repository(repo)
        write_stdout(
            json.dumps(
                {
                    "job": "watch",
                    "repo": target,
                    "pull": pull,
                    "head": head,
                    "dry_run": True,
                    "action": "dry_run",
                }
            )
            + "\n"
        )
        return

    from devops_cli.roadmap.steps.watch import watch

    target = _repository(repo)
    try:
        verdict = watch(target, pull, expected_head=head)
    except DevOpsCLIError as exc:
        print_error(f"Could not watch PR #{pull}: {exc}", safe=True)
        raise typer.Exit(exc.exit_code) from exc

    payload = {
        "job": "watch",
        "repo": target,
        "pull": pull,
        "head": head,
        "verdict": verdict.verdict.value,
        "check": verdict.check,
        "failure_class": (
            verdict.failure_class.value
            if isinstance(verdict.failure_class, FailureClass)
            else verdict.failure_class
        ),
        "reason": verdict.reason,
    }
    write_stdout(json.dumps(payload) + "\n")
