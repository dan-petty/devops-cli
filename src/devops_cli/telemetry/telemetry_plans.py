"""Planned requests for Dashboard and Telemetry commands in dry-run mode.

A dry run makes zero external requests and returns ordered PlannedRequest items (#412, #886).
"""

from __future__ import annotations

import shlex
from datetime import UTC, datetime
from pathlib import Path

from devops_cli.dry_run.requests import PlannedRequest


def plan_dashboard() -> list[PlannedRequest]:
    """Generate planned requests for workstation dashboard status probes."""
    return [
        PlannedRequest(
            method="kubectl",
            target="get pods -A",
            argv=("kubectl", "get", "pods", "-A"),
        ),
        PlannedRequest(
            method="docker",
            target="ps",
            argv=("docker", "ps", "--format", "json"),
        ),
        PlannedRequest(
            method="GET",
            target="http://localhost:4318/v1/traces",
        ),
        PlannedRequest(
            method="sqlite",
            target="review_sessions.db",
        ),
        PlannedRequest(
            method="valkey",
            target="INFO",
        ),
    ]


def plan_telemetry_status(endpoint: str) -> list[PlannedRequest]:
    """Generate planned requests for telemetry status collector probe."""
    return [
        PlannedRequest(
            method="PROBE",
            target=f"{endpoint}/v1/traces",
        )
    ]


def plan_telemetry_connect(
    context: str | None,
    namespace: str,
    service: str,
    save: bool,
) -> list[PlannedRequest]:
    """Generate planned requests for telemetry connect cluster probe."""
    argv: tuple[str, ...]
    if context:
        argv = (
            "kubectl",
            "--context",
            context,
            "get",
            "service",
            service,
            "-n",
            namespace,
            "-o",
            "json",
        )
    else:
        argv = ("kubectl", "get", "service", service, "-n", namespace, "-o", "json")

    return [
        PlannedRequest(
            method="kubectl",
            target=f"service/{service}",
            argv=argv,
        ),
        PlannedRequest(
            method="PROBE",
            target="<collector-endpoint>",
        ),
    ]


def plan_telemetry_test(name: str, endpoint: str) -> list[PlannedRequest]:
    """Generate planned requests for telemetry test trace emission."""
    return [
        PlannedRequest(
            method="POST",
            target=f"{endpoint}/v1/traces",
            stdin=f"<span-payload:{name}>",
        )
    ]


def plan_telemetry_profile(
    command: str | None,
    trace_id: str | None,
    tempo_url: str | None,
) -> list[PlannedRequest]:
    """Generate planned requests for telemetry profile trace inspection."""
    requests: list[PlannedRequest] = []
    if command:
        argv = tuple(shlex.split(command))
        requests.append(
            PlannedRequest(
                method="exec",
                target=command,
                argv=argv,
            )
        )
    target_trace = trace_id or "<trace-id>"
    base_tempo = tempo_url or "<tempo-url>"
    requests.append(
        PlannedRequest(
            method="GET",
            target=f"{base_tempo}/api/traces/{target_trace}",
        )
    )
    return requests


def plan_telemetry_semconv_refresh(commit: str) -> list[PlannedRequest]:
    """Generate planned requests for semantic conventions refresh."""
    from devops_cli.telemetry.semconv import weaver_package_argv

    argv = tuple(weaver_package_argv("weaver", commit, Path("<tmp>/package")))
    return [
        PlannedRequest(
            method="weaver",
            target=f"registry@{commit}",
            argv=argv,
        )
    ]


def plan_telemetry_usage_errors(
    *,
    source: str,
    start: datetime,
    end: datetime,
    loki_url: str | None = None,
) -> list[PlannedRequest]:
    """Generate planned requests for `devops telemetry usage-errors`."""
    from devops_cli.config.constants import CONST_LOKI_PAGE_LIMIT
    from devops_cli.telemetry.usage_error_report import USAGE_ERRORS_LOGQL, UsageSource

    if source != UsageSource.LOKI:
        return []

    from devops_cli.k8s.logql import resolve_loki_url

    base_loki = resolve_loki_url(loki_url).strip().rstrip("/")
    return [
        PlannedRequest(
            method="GET",
            target=f"{base_loki}/loki/api/v1/query_range",
            stdin=(
                f"query={USAGE_ERRORS_LOGQL} (start={_plan_instant(start)}, "
                f"end={_plan_instant(end)}, limit={CONST_LOKI_PAGE_LIMIT})"
            ),
        )
    ]


def _plan_instant(moment: datetime) -> str:
    """Return `moment` in ISO-8601 UTC, such as `2026-11-13T00:00:00Z`."""
    return moment.astimezone(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")
