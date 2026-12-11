"""`devops k8s valkey-roadmap-check`: verify perimeter, ACL, settings, skew, windows, sentinel (#4563)."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated

import typer

from devops_cli.config.constants import CONST_GH_RATE_LIMIT_CLOCK_SKEW_BOUND_SECONDS
from devops_cli.dry_run import PlannedRequest, dry_run_class, render_request_plan
from devops_cli.dry_run.state import is_dry_run, set_dry_run
from devops_cli.exceptions.valkey import ValkeyError
from devops_cli.k8s.cluster_job import JOB_NAMESPACE
from devops_cli.k8s.context import resolve_context
from devops_cli.k8s.service_probe import PodTarget, plan_probe_from_pod, probe_from_pod
from devops_cli.lang import HELP
from devops_cli.output import TableColumn, TablePayload, print, print_error, print_success
from devops_cli.roadmap.shared_state import (
    SENTINEL_KEY,
    RequestLimits,
    RequestWindows,
    SharedState,
)
from devops_cli.valkey.client import ValkeyClient

_VALKEY_SERVICE_HOST = "valkey-roadmap.devops.svc.cluster.local"
_VALKEY_PORT = 6379
_PROBE_NAMESPACE = "default"
_PROBE_PREFIX = "valkey-roadmap-perimeter"
_PROBE_TARGET = PodTarget("<valkey-roadmap>", _VALKEY_SERVICE_HOST, _VALKEY_PORT)


@dataclass(frozen=True)
class CheckRow:
    """One check of `valkey-roadmap`, its target, observed result, and pass verdict."""

    check: str
    target: str
    result: str
    passed: bool


def _check_perimeter(perimeter_blocked: Callable[[], bool]) -> CheckRow:
    blocked = perimeter_blocked()
    return CheckRow(
        check="perimeter",
        target=f"valkey-roadmap:{_VALKEY_PORT}",
        result="blocked from other namespace" if blocked else "reachable from other namespace",
        passed=blocked,
    )


def _check_acl(acl_verified: Callable[[], tuple[bool, str]]) -> CheckRow:
    passed, detail = acl_verified()
    return CheckRow(check="acl", target="valkey-roadmap", result=detail, passed=passed)


def _check_appendonly(appendonly_value: Callable[[], str]) -> CheckRow:
    value = appendonly_value().strip().lower()
    return CheckRow(
        check="appendonly",
        target="valkey-roadmap",
        result=f"appendonly={value or 'unset'}",
        passed=value == "yes",
    )


def _check_clock_skew(state: SharedState) -> CheckRow:
    skew = abs(state.clock_skew())
    limit = CONST_GH_RATE_LIMIT_CLOCK_SKEW_BOUND_SECONDS
    return CheckRow(
        check="clock-skew",
        target="valkey-roadmap",
        result=f"{skew:.2f}s (limit {limit:.1f}s)",
        passed=skew <= limit,
    )


def _check_shared_window(
    router_client: ValkeyClient, sweep_client: ValkeyClient, installation: str
) -> CheckRow:
    probe_id = f"check-{installation}-{int(time.time())}"
    limits = RequestLimits(per_hour=10, content_per_minute=10, content_per_hour=10)
    router_win = RequestWindows(router_client, probe_id, limits)
    sweep_win = RequestWindows(sweep_client, probe_id, limits)
    router_win.admit()
    sweep_win.admit()
    router_seen, sweep_seen = router_win.spent(), sweep_win.spent()
    keys = router_client.keys(f"roadmap:v1:limits:LIMITER/{probe_id}/*")
    if keys:
        router_client.execute("DEL", *keys)
    passed = router_seen == 2 and sweep_seen == 2
    return CheckRow(
        check="shared-window",
        target="valkey-roadmap",
        result=f"router={router_seen}, sweep={sweep_seen}",
        passed=passed,
    )


def _check_sentinel(state: SharedState, *, init_sentinel: bool) -> CheckRow:
    if init_sentinel:
        wrote = state.write_sentinel()
        return CheckRow(
            check="sentinel",
            target=SENTINEL_KEY,
            result="written on new store" if wrote else "already present",
            passed=True,
        )
    try:
        state.require_sentinel()
    except Exception as exc:  # noqa: BLE001
        return CheckRow(check="sentinel", target=SENTINEL_KEY, result=str(exc), passed=False)
    return CheckRow(check="sentinel", target=SENTINEL_KEY, result="present", passed=True)


def run_valkey_roadmap_checks(
    *,
    router_client: ValkeyClient,
    sweep_client: ValkeyClient,
    installation: str,
    perimeter_blocked: Callable[[], bool],
    acl_verified: Callable[[], tuple[bool, str]],
    appendonly_value: Callable[[], str],
    clock: Callable[[], float] = time.time,
    init_sentinel: bool = False,
) -> list[CheckRow]:
    """Run all six `valkey-roadmap` verification checks and return each row's verdict."""
    state = SharedState(router_client, installation, clock=clock)
    return [
        _check_perimeter(perimeter_blocked),
        _check_acl(acl_verified),
        _check_appendonly(appendonly_value),
        _check_clock_skew(state),
        _check_shared_window(router_client, sweep_client, installation),
        _check_sentinel(state, init_sentinel=init_sentinel),
    ]


def _default_perimeter_blocked(context: str | None) -> bool:
    rows = probe_from_pod(
        namespace=_PROBE_NAMESPACE,
        labels={},
        targets=[_PROBE_TARGET],
        name_prefix=_PROBE_PREFIX,
        context=context,
    )
    return not any(row.reached for row in rows)


def _live_acl_check(router_client: ValkeyClient, sweep_client: ValkeyClient) -> tuple[bool, str]:
    """Verify `router` and `sweep` enforce their ACL scopes."""
    try:
        router_client.execute("PING")
        sweep_client.execute("PING")
    except ValkeyError as exc:
        return False, f"ACL auth failed: {exc}"
    try:
        sweep_client.execute("SET", "roadmap:v1:delivery:acl-probe", "1", "EX", "5")
    except ValkeyError:
        return True, "router and sweep authenticated; sweep refused delivery write"
    return False, "sweep was allowed to write roadmap:v1:delivery:*"


def _live_appendonly(client: ValkeyClient) -> str:
    try:
        result = client.execute("CONFIG", "GET", "appendonly")
    except ValkeyError:
        return "unreadable"
    if isinstance(result, dict):
        return str(result.get("appendonly", ""))
    if isinstance(result, (list, tuple)) and len(result) >= 2:
        return str(result[1])
    return ""


def _run_live_checks(
    *, context: str | None, installation: str, init_sentinel: bool
) -> list[CheckRow]:
    """Execute live checks against `valkey-roadmap` using the configured roadmap state client."""
    from devops_cli.roadmap.shared_state import shared_state_client

    client = shared_state_client()
    return run_valkey_roadmap_checks(
        router_client=client,
        sweep_client=client,
        installation=installation,
        perimeter_blocked=lambda: _default_perimeter_blocked(context),
        acl_verified=lambda: _live_acl_check(client, client),
        appendonly_value=lambda: _live_appendonly(client),
        init_sentinel=init_sentinel,
    )


def _plan(context: str | None, *, init_sentinel: bool) -> list[PlannedRequest]:
    requests = list(
        plan_probe_from_pod(
            namespace=_PROBE_NAMESPACE,
            labels={},
            targets=[_PROBE_TARGET],
            name_prefix=_PROBE_PREFIX,
            context=context,
        )
    )
    requests.append(
        PlannedRequest(
            method="VALKEY",
            target=f"{JOB_NAMESPACE}/valkey-roadmap:{_VALKEY_PORT}",
            repeat="ACL, CONFIG GET appendonly, TIME, shared window"
            + (", SET NX sentinel" if init_sentinel else ", EXISTS sentinel"),
        )
    )
    return requests


def _print_rows(rows: list[CheckRow]) -> None:
    print(
        TablePayload(
            title="valkey-roadmap check",
            columns=[
                TableColumn(header="Check"),
                TableColumn(header="Target"),
                TableColumn(header="Result"),
                TableColumn(header="Verdict"),
            ],
            rows=[
                [row.check, row.target, row.result, "pass" if row.passed else "FAIL"]
                for row in rows
            ],
        )
    )


@dry_run_class("request-plan")
def valkey_roadmap_check_cmd(
    installation: Annotated[
        str,
        typer.Option("--installation", help=HELP.k8s.valkey_roadmap_check_installation),
    ] = "check",
    init_sentinel: Annotated[
        bool,
        typer.Option("--init-sentinel", help=HELP.k8s.valkey_roadmap_check_init_sentinel),
    ] = False,
    context: Annotated[
        str | None,
        typer.Option("--context", "-c", help=HELP.options.context),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Verify `valkey-roadmap` perimeter, ACL users, `appendonly`, clock skew, shared windows and
    sentinel. Pass `--init-sentinel` to write `roadmap:v1:sentinel` on a new store."""
    if dry_run:
        set_dry_run(True)
    resolved = resolve_context(context)
    if is_dry_run():
        render_request_plan(
            "devops k8s valkey-roadmap-check would make these calls:",
            _plan(resolved, init_sentinel=init_sentinel),
        )
        return

    rows = _run_live_checks(
        context=resolved, installation=installation, init_sentinel=init_sentinel
    )
    _print_rows(rows)
    failed = [row for row in rows if not row.passed]
    if failed:
        summary = "; ".join(f"{row.check}: {row.result}" for row in failed)
        print_error(f"valkey-roadmap check failed ({len(failed)}): {summary}", prefix=False)
        raise typer.Exit(1)
    print_success(f"valkey-roadmap check passed ({len(rows)}/{len(rows)}).")


__all__ = ["CheckRow", "run_valkey_roadmap_checks", "valkey_roadmap_check_cmd"]
