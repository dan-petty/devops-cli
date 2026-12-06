"""Multi-pod live log streamer with Stern integration and native kubectl fallback."""

from __future__ import annotations

import shutil
import subprocess
from typing import Final

from devops_cli.config.commands import (
    BIN_STERN,
    build_kubectl_cmd,
    build_stern_cmd,
)
from devops_cli.config.defaults import (
    DEFAULT_LOG_TAIL_LINES,
    DEFAULT_SUBPROCESS_TIMEOUT_SECONDS,
)
from devops_cli.core.process import run_subprocess
from devops_cli.dry_run import is_dry_run, render_dry_run_result
from devops_cli.exceptions.k8s import KubernetesLoggingError
from devops_cli.output import print_info
from devops_cli.telemetry.tracer import trace_span

# A follow session outlives the 1,800 s default of `run_subprocess`: one working day, as the
# preview server of the documentation uses. One module reads it, so it stays here.
_FOLLOW_TIMEOUT_SECONDS: Final = 8 * 3600.0


def stream_logs_argv(
    pod_query: str,
    namespace: str | None = None,
    container: str | None = None,
    tail: int = DEFAULT_LOG_TAIL_LINES,
    follow: bool = False,
) -> list[str]:
    """Build the argv of `devops k8s stream-logs`: stern when it is on PATH, else kubectl logs.

    The run and the dry-run plan call this one builder, so both give the same argument list.
    """
    if shutil.which(BIN_STERN):
        return build_stern_cmd(
            pod_query=pod_query,
            namespace=namespace,
            container=container,
            tail_lines=tail,
            follow=follow,
        )
    k_args = ["logs", "-l", f"app={pod_query}", f"--tail={tail}"]
    if namespace:
        k_args.extend(["-n", namespace])
    if container:
        k_args.extend(["-c", container])
    if follow:
        k_args.append("-f")
    return build_kubectl_cmd(k_args)


def _stream_limit(follow: bool) -> float:
    """The bound of one stream: one working day for a follower, else the subprocess default."""
    return _FOLLOW_TIMEOUT_SECONDS if follow else DEFAULT_SUBPROCESS_TIMEOUT_SECONDS


def stream_multi_pod_logs(
    pod_query: str,
    namespace: str | None = None,
    container: str | None = None,
    tail_lines: int = DEFAULT_LOG_TAIL_LINES,
    follow: bool = False,
    dry_run: bool = False,
) -> int:
    """Stream logs across multiple pods matching a query pattern."""
    if dry_run or is_dry_run():
        render_dry_run_result(
            command="devops k8s stream-logs",
            action="stream_multi_pod_logs",
            details={
                "pod_query": pod_query,
                "namespace": namespace or "default",
                "container": container,
                "tail_lines": tail_lines,
                "follow": follow,
            },
        )
        return 0

    from devops_cli.core.validation import validate_k8s_name

    if namespace:
        validate_k8s_name(namespace, "namespace", namespace=True)
    if container:
        validate_k8s_name(container, "container")

    with trace_span("k8s.stream_logs", attributes={"pod_query": pod_query}):
        argv = stream_logs_argv(
            pod_query=pod_query,
            namespace=namespace,
            container=container,
            tail=tail_lines,
            follow=follow,
        )
        if argv[0] != BIN_STERN:
            print_info(
                "[muted]Stern not found in PATH; falling back to kubectl logs selector[/muted]",
                prefix=False,
            )

        limit = _stream_limit(follow)
        try:
            proc = run_subprocess(
                argv,
                check=False,
                capture_output=False,
                timeout=limit,
            )
        except subprocess.TimeoutExpired as exc:
            raise KubernetesLoggingError(
                f"stream-logs stopped after {int(limit)} s",
                details={"pod_query": pod_query, "timeout_seconds": int(limit)},
            ) from exc
        return proc.returncode
