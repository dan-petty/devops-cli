"""Shared helper for viewing GitHub workflow run details and logs."""

from __future__ import annotations

import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

from devops_cli.config.defaults import DEFAULT_GH_RUN_LOG_TIMEOUT_SECONDS
from devops_cli.github.rate_limiter import run_gh
from devops_cli.security.sanitizer import mask_secrets

if TYPE_CHECKING:
    from devops_cli.dry_run.requests import PlannedRequest

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RunViewResult:
    """Result of viewing a workflow run log."""

    returncode: int
    stdout: str
    stderr: str


def run_view_args(
    run_id: int | str,
    *,
    log_failed: bool = False,
    full_log: bool = False,
    job: str | None = None,
    json_fields: str | None = None,
    jq_expr: str | None = None,
    attempt: int | None = None,
    exit_status: bool = False,
    repo: str | None = None,
) -> list[str]:
    """Build the `gh run view` argument list."""
    cmd = ["run", "view", str(run_id)]
    if log_failed:
        cmd.append("--log-failed")
    elif full_log:
        cmd.append("--log")
    if job:
        cmd.extend(["--job", str(job)])
    if json_fields is not None:
        cmd.extend(["--json", json_fields])
    if jq_expr is not None:
        cmd.extend(["--jq", jq_expr])
    if attempt is not None:
        cmd.extend(["--attempt", str(attempt)])
    if exit_status:
        cmd.append("--exit-status")
    if repo:
        cmd.extend(["--repo", str(repo)])
    return cmd


def fetch_workflow_run_view(
    run_id: int | str,
    *,
    log_failed: bool = False,
    full_log: bool = False,
    job: str | None = None,
    json_fields: str | None = None,
    jq_expr: str | None = None,
    attempt: int | None = None,
    exit_status: bool = False,
    repo: str | None = None,
    runner: Callable[..., Any] = run_gh,
    timeout: float = DEFAULT_GH_RUN_LOG_TIMEOUT_SECONDS,
) -> RunViewResult:
    """Execute `gh run view` with rate limiting, timeouts, and masked output."""
    cmd = run_view_args(
        run_id,
        log_failed=log_failed,
        full_log=full_log,
        job=job,
        json_fields=json_fields,
        jq_expr=jq_expr,
        attempt=attempt,
        exit_status=exit_status,
        repo=repo,
    )
    res = runner(cmd, check=False, timeout=timeout)
    stdout_masked = mask_secrets(res.stdout or "")
    stderr_masked = mask_secrets(res.stderr or "")
    return RunViewResult(
        returncode=res.returncode,
        stdout=stdout_masked,
        stderr=stderr_masked,
    )


def view_failed_job(
    repo: str, link: str, *, timeout: float = DEFAULT_GH_RUN_LOG_TIMEOUT_SECONDS
) -> RunViewResult | None:
    """The log of the failed steps of the job that `link`, the link of a check, names, or of its
    full run when it names no job. None when the link names no run."""
    parts = PurePosixPath(urlsplit(link).path).parts
    if "runs" not in parts:
        return None
    run, kind, job = (*parts[parts.index("runs") + 1 :], "", "", "")[:3]
    if not run:
        return None
    return fetch_workflow_run_view(
        run, log_failed=True, job=job if kind == "job" and job else None, repo=repo, timeout=timeout
    )


def runs_view_requests(
    run_id: int | str,
    *,
    log_failed: bool = False,
    full_log: bool = False,
    job: str | None = None,
    json_fields: str | None = None,
    jq_expr: str | None = None,
    attempt: int | None = None,
    exit_status: bool = False,
    repo: str | None = None,
) -> list[PlannedRequest]:
    """Planned requests for viewing a workflow run."""
    from devops_cli.roadmap.request_plan import planned_gh

    args = run_view_args(
        run_id,
        log_failed=log_failed,
        full_log=full_log,
        job=job,
        json_fields=json_fields,
        jq_expr=jq_expr,
        attempt=attempt,
        exit_status=exit_status,
        repo=repo,
    )
    return [planned_gh(args, f"repos/{repo or '<repo>'}/actions/runs/{run_id}")]


def runs_list_args(
    limit: int | None = None,
    branch: str | None = None,
    workflow: str | None = None,
    status: str | None = None,
    json_fields: str | None = None,
    jq_expr: str | None = None,
    repo: str | None = None,
) -> list[str]:
    """Build the `gh run list` argument list forwarding only caller-supplied options (#8468)."""
    cmd = ["run", "list"]
    if limit is not None:
        cmd.extend(["--limit", str(limit)])
    if branch is not None:
        cmd.extend(["--branch", branch])
    if workflow is not None:
        cmd.extend(["--workflow", workflow])
    if status is not None:
        cmd.extend(["--status", status])
    if json_fields is not None:
        cmd.extend(["--json", json_fields])
    if jq_expr is not None:
        cmd.extend(["--jq", jq_expr])
    if repo is not None:
        cmd.extend(["--repo", repo])
    return cmd


def runs_list_requests(
    limit: int | None = None,
    branch: str | None = None,
    workflow: str | None = None,
    status: str | None = None,
    json_fields: str | None = None,
    jq_expr: str | None = None,
    repo: str | None = None,
) -> list[PlannedRequest]:
    """Planned requests for listing workflow runs."""
    from devops_cli.roadmap.request_plan import planned_gh

    args = runs_list_args(
        limit=limit,
        branch=branch,
        workflow=workflow,
        status=status,
        json_fields=json_fields,
        jq_expr=jq_expr,
        repo=repo,
    )
    return [planned_gh(args, f"repos/{repo or '<repo>'}/actions/runs")]


def run_download_args(
    run_id: int | str | None = None,
    *,
    name: Sequence[str] = (),
    pattern: Sequence[str] = (),
    dir_path: str | None = None,
    repo: str | None = None,
) -> list[str]:
    """Build the `gh run download` argument list (#8468)."""
    cmd = ["run", "download"]
    if run_id is not None:
        cmd.append(str(run_id))
    for item in name:
        cmd.extend(["--name", item])
    for glob in pattern:
        cmd.extend(["--pattern", glob])
    if dir_path is not None:
        cmd.extend(["--dir", dir_path])
    if repo is not None:
        cmd.extend(["--repo", repo])
    return cmd


def runs_download_requests(
    run_id: int | str | None = None,
    *,
    name: Sequence[str] = (),
    pattern: Sequence[str] = (),
    dir_path: str | None = None,
    repo: str | None = None,
) -> list[PlannedRequest]:
    """Planned requests for downloading workflow run artifacts."""
    from devops_cli.roadmap.request_plan import planned_gh

    args = run_download_args(run_id, name=name, pattern=pattern, dir_path=dir_path, repo=repo)
    target = (
        f"repos/{repo or '<repo>'}/actions/runs/{run_id}/artifacts"
        if run_id is not None
        else f"repos/{repo or '<repo>'}/actions/artifacts"
    )
    return [planned_gh(args, target)]
