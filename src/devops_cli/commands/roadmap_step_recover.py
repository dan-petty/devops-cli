"""`devops roadmap step recover`: free stale item check-outs against Kubernetes state (#5524)."""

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
from devops_cli.roadmap.request_plan import StoreRequests


def _repository(repo: str | None) -> str:
    """`--repo`, or the origin of the checkout without network access."""
    target = repo or get_repo_origin_name(find_repo_root(Path.cwd()))
    if not target or "/" not in target:
        print_error("Cannot resolve the repository; pass --repo owner/name.")
        raise typer.Exit(1)
    return target


@dry_run_class("request-plan")
def recover_cmd(
    repo: Annotated[str | None, typer.Option("--repo", "-R", help=HELP.roadmap.repo)] = None,
    confirm: Annotated[
        bool, typer.Option("--confirm", help=HELP.roadmap.step_recover_confirm)
    ] = False,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help=HELP.roadmap.step_recover_dry_run)
    ] = False,
) -> None:
    """Free stale item check-outs against Kubernetes Job and pod status (#5524)."""
    target = _repository(repo)
    if dry_run or is_dry_run() or not confirm:
        requests = [req.line() for req in StoreRequests(target).items()]
        write_stdout(json.dumps({"dry_run": True, "repo": target, "requests": requests}) + "\n")
        return

    from devops_cli.github.request_scope import request_scope
    from devops_cli.roadmap.checkout import recover_checkouts
    from devops_cli.roadmap.job_result import job_lines_to_stderr
    from devops_cli.roadmap.stores.store import get_roadmap_store

    try:
        with job_lines_to_stderr(), request_scope(repo=target, row="recover"):
            store = get_roadmap_store(target)
            recovered = recover_checkouts(store, repo=target)
    except DevOpsCLIError as exc:
        print_error(f"Could not recover check-outs: {exc}", safe=True)
        raise typer.Exit(1) from exc

    payload = [
        {"number": r.number, "job": r.job.value, "unit": r.unit, "result": r.result}
        for r in recovered
    ]
    write_stdout(json.dumps({"repo": target, "recovered": payload}) + "\n")
