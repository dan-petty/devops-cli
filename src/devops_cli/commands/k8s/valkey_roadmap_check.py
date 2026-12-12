"""`devops k8s valkey-roadmap-check`: verify the perimeter, the ACL users, the settings, the clock
skew, the shared windows and the sentinel of `valkey-roadmap` (#4563, #9468).

On a workstation, the command probes the perimeter from a pod of namespace `default`, and runs the
rows of the store in a Job of namespace `devops` from CronJob `valkey-roadmap-check`. The Job gets
the passwords of the ACL users `router`, `sweep` and `metrics` from Secret
`devops/valkey-roadmap-auth`, so a workstation needs no `roadmap.state.url` and sees no password.
With `--in-cluster`, the command runs the rows of the store in this process, as the Job does.

The sentinel row runs first, and each row catches its own error, so a row that fails does not stop
a later row. The exit status is 0 when each row passes, 75 when each failed row failed because the
store did not answer (a fault that can pass), and 1 in each other case: a store that holds no
sentinel, a refusal of the ACL, a wrong password, a missing setting or an ACL that is too wide.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Annotated

import typer

from devops_cli.commands.k8s.cluster_jobs import (
    DEFAULT_JOB_START_TIMEOUT_SECONDS,
    dry_run_job,
    execute_job,
)
from devops_cli.config.constants import (
    CONST_EXIT_TEMPFAIL,
    CONST_GH_RATE_LIMIT_CLOCK_SKEW_BOUND_SECONDS,
)
from devops_cli.dry_run import PlannedRequest, dry_run_class, render_request_plan
from devops_cli.dry_run.state import is_dry_run, set_dry_run
from devops_cli.exceptions import ConfigurationError, DevOpsCLIError
from devops_cli.exceptions.valkey import (
    ValkeyAuthenticationError,
    ValkeyCommandError,
    ValkeyConnectionError,
    ValkeyTimeoutError,
)
from devops_cli.k8s.cluster_job import JOB_NAMESPACE, VALKEY_ROADMAP_CHECK_TEMPLATE
from devops_cli.k8s.context import resolve_context
from devops_cli.k8s.service_probe import PodTarget, plan_probe_from_pod, probe_from_pod
from devops_cli.lang import HELP, MESSAGES
from devops_cli.output import TableColumn, TablePayload, print, print_error, print_success
from devops_cli.roadmap.shared_state import (
    SENTINEL_KEY,
    RequestLimits,
    RequestWindows,
    SharedState,
    shared_state_client,
)
from devops_cli.valkey.cache import roadmap_state_client_as
from devops_cli.valkey.client import ValkeyClient

_VALKEY_SERVICE_HOST = "valkey-roadmap.devops.svc.cluster.local"
_VALKEY_PORT = 6379
_STORE = "valkey-roadmap"
_PROBE_NAMESPACE = "default"
_PROBE_PREFIX = "valkey-roadmap-perimeter"
_PROBE_TARGET = PodTarget("<valkey-roadmap>", _VALKEY_SERVICE_HOST, _VALKEY_PORT)
# The key of a delivery mark that the acl row asks sweep to write: the ACL must refuse it.
_ACL_PROBE_KEY = "roadmap:v1:delivery:acl-probe"
# The variables of the passwords of the two users that only this command reads (#9468).
_SWEEP_VARIABLE = "DEVOPS_CLI_ROADMAP_STATE_SWEEP_PASSWORD"
_METRICS_VARIABLE = "DEVOPS_CLI_ROADMAP_STATE_METRICS_PASSWORD"


class Row(StrEnum):
    """A row of the check. Each row but `perimeter` reads the store."""

    PERIMETER = "perimeter"
    SENTINEL = "sentinel"
    ACL = "acl"
    APPENDONLY = "appendonly"
    CLOCK_SKEW = "clock-skew"
    SHARED_WINDOW = "shared-window"


# The rows of the store, in the order that they run: the sentinel first, so its read (and the
# write of `--init-sentinel`) never waits for a later row.
STORE_ROWS = (Row.SENTINEL, Row.ACL, Row.APPENDONLY, Row.CLOCK_SKEW, Row.SHARED_WINDOW)


@dataclass(frozen=True)
class CheckRow:
    """One check of `valkey-roadmap`: its target, observed result and pass verdict.
    `unanswered` is True when the row failed only because the store did not answer."""

    check: str
    target: str
    result: str
    passed: bool
    unanswered: bool = False


@dataclass(frozen=True)
class StoreClients:
    """The clients of the rows of the store: the user of `roadmap.state.username`, and `sweep` and
    `metrics` when their passwords are set. A client that is None gives the error that says why."""

    user: ValkeyClient | None
    sweep: ValkeyClient | None = None
    metrics: ValkeyClient | None = None
    user_error: DevOpsCLIError | None = None

    def need_user(self) -> ValkeyClient:
        if self.user is None:
            raise self.user_error or ConfigurationError(MESSAGES.serve.shared_state_unconfigured)
        return self.user

    def need_sweep(self) -> ValkeyClient:
        if self.sweep is None:
            raise ConfigurationError(
                MESSAGES.k8s.valkey_roadmap_check_no_credential.format(
                    variable=_SWEEP_VARIABLE, user="sweep"
                ),
                key="roadmap.state.sweep_password",
            )
        return self.sweep

    def need_metrics(self) -> ValkeyClient:
        if self.metrics is None:
            raise ConfigurationError(
                MESSAGES.k8s.valkey_roadmap_check_no_credential.format(
                    variable=_METRICS_VARIABLE, user="metrics"
                ),
                key="roadmap.state.metrics_password",
            )
        return self.metrics


def _did_not_answer(error: BaseException) -> bool:
    """Whether `error`, or an error that it comes from, is a connection or timeout failure, and
    no refusal of the password or the user."""
    seen: BaseException | None = error
    while seen is not None:
        if isinstance(seen, ValkeyAuthenticationError):
            return False
        if isinstance(seen, (ValkeyConnectionError, ValkeyTimeoutError)):
            return True
        seen = seen.__cause__
    return False


def _row(check: Row, target: str, run: Callable[[], tuple[str, bool]]) -> CheckRow:
    """Run one row. An error of the project becomes a FAIL row that names its class and its text,
    so the next rows still run."""
    try:
        result, passed = run()
    except DevOpsCLIError as exc:
        return CheckRow(
            check=check,
            target=target,
            result=f"{type(exc).__name__}: {exc}",
            passed=False,
            unanswered=_did_not_answer(exc),
        )
    return CheckRow(check=check, target=target, result=result, passed=passed)


def _refused(error: ValkeyCommandError) -> bool:
    """Whether the server refused the command with NOPERM."""
    from valkey.exceptions import NoPermissionError

    return isinstance(error.__cause__, NoPermissionError)


def _sentinel(
    clients: StoreClients, installation: str, clock: Callable[[], float], *, init_sentinel: bool
) -> tuple[str, bool]:
    state = SharedState(clients.need_user(), installation, clock=clock)
    result = "present"
    if init_sentinel:
        result = "written on a new store" if state.write_sentinel() else "already present"
    state.require_sentinel()
    if clients.sweep is not None:
        SharedState(clients.sweep, installation).require_sentinel()
        result += ", read as sweep too"
    return result, True


def _sweep_refuses(sweep: ValkeyClient, *command: str) -> bool:
    try:
        sweep.execute(*command)
    except ValkeyCommandError as exc:
        if _refused(exc):
            return True
        raise
    return False


def _acl(clients: StoreClients) -> tuple[str, bool]:
    user, sweep = clients.need_user(), clients.need_sweep()
    user.execute("PING")
    sweep.execute("PING")
    # PERSIST is a write that changes nothing when the ACL admits it: the sentinel has no TTL.
    wide = [
        name
        for name, command in (
            (_ACL_PROBE_KEY, ("SET", _ACL_PROBE_KEY, "1", "EX", "5")),
            (SENTINEL_KEY, ("PERSIST", SENTINEL_KEY)),
        )
        if not _sweep_refuses(sweep, *command)
    ]
    if wide:
        return f"sweep was allowed to write {', '.join(wide)}", False
    return "router and sweep authenticated; sweep refused a delivery and a sentinel write", True


def _appendonly(clients: StoreClients) -> tuple[str, bool]:
    reply = clients.need_metrics().execute("CONFIG", "GET", "appendonly")
    value = ""
    if isinstance(reply, dict):
        value = str(reply.get("appendonly", ""))
    elif isinstance(reply, (list, tuple)) and len(reply) >= 2:
        value = str(reply[1])
    value = value.strip().lower()
    return f"appendonly={value or 'unset'}", value == "yes"


def _clock_skew(clients: StoreClients, clock: Callable[[], float]) -> tuple[str, bool]:
    skew = abs(SharedState(clients.need_user(), "check", clock=clock).clock_skew())
    limit = CONST_GH_RATE_LIMIT_CLOCK_SKEW_BOUND_SECONDS
    return f"{skew:.2f}s (limit {limit:.1f}s)", skew <= limit


def _shared_window(
    clients: StoreClients, installation: str, clock: Callable[[], float]
) -> tuple[str, bool]:
    user, sweep = clients.need_user(), clients.need_sweep()
    probe = f"check-{installation}-{int(clock())}"
    limits = RequestLimits(per_hour=10, content_per_minute=10, content_per_hour=10)
    user_windows = RequestWindows(user, probe, limits)
    try:
        user_windows.admit()
        sweep_windows = RequestWindows(sweep, probe, limits)
        sweep_windows.admit()
        user_seen, sweep_seen = user_windows.spent(), sweep_windows.spent()
    finally:
        user_windows.clear()
    return f"router={user_seen}, sweep={sweep_seen}", user_seen == 2 and sweep_seen == 2


def run_store_rows(
    clients: StoreClients,
    rows: Sequence[Row],
    *,
    installation: str,
    init_sentinel: bool = False,
    clock: Callable[[], float] = time.time,
) -> list[CheckRow]:
    """Run the rows of the store that `rows` names, in the order of `STORE_ROWS`."""
    runs: dict[Row, Callable[[], tuple[str, bool]]] = {
        Row.SENTINEL: lambda: _sentinel(clients, installation, clock, init_sentinel=init_sentinel),
        Row.ACL: lambda: _acl(clients),
        Row.APPENDONLY: lambda: _appendonly(clients),
        Row.CLOCK_SKEW: lambda: _clock_skew(clients, clock),
        Row.SHARED_WINDOW: lambda: _shared_window(clients, installation, clock),
    }
    return [
        _row(row, SENTINEL_KEY if row is Row.SENTINEL else _STORE, runs[row])
        for row in STORE_ROWS
        if row in rows
    ]


def exit_code(rows: Sequence[CheckRow]) -> int:
    """0 when each row passed, 75 when each failed row failed because the store did not answer,
    and 1 otherwise."""
    failed = [row for row in rows if not row.passed]
    if not failed:
        return 0
    return CONST_EXIT_TEMPFAIL if all(row.unanswered for row in failed) else 1


def _store_clients() -> StoreClients:
    """The clients of the settings: the configured user, and sweep and metrics when their
    passwords are set."""
    from devops_cli.config.settings import (
        get_roadmap_state_metrics_password,
        get_roadmap_state_sweep_password,
        load_settings,
    )

    try:
        user: ValkeyClient | None = shared_state_client()
        error: DevOpsCLIError | None = None
    except DevOpsCLIError as exc:
        user, error = None, exc
    settings = load_settings()
    sweep_password = get_roadmap_state_sweep_password(settings)
    metrics_password = get_roadmap_state_metrics_password(settings)
    return StoreClients(
        user=user,
        sweep=roadmap_state_client_as("sweep", sweep_password) if sweep_password else None,
        metrics=roadmap_state_client_as("metrics", metrics_password) if metrics_password else None,
        user_error=error,
    )


def _perimeter(context: str | None) -> CheckRow:
    def run() -> tuple[str, bool]:
        rows = probe_from_pod(
            namespace=_PROBE_NAMESPACE,
            labels={},
            targets=[_PROBE_TARGET],
            name_prefix=_PROBE_PREFIX,
            context=context,
        )
        blocked = not any(row.reached for row in rows)
        result = "blocked from other namespace" if blocked else "reachable from other namespace"
        return result, blocked

    return _row(Row.PERIMETER, f"{_STORE}:{_VALKEY_PORT}", run)


def _job_args(rows: Sequence[Row], only: bool, installation: str, init_sentinel: bool) -> list[str]:
    """The args of the container of the check Job: the same command, with `--in-cluster`."""
    args = ["k8s", "valkey-roadmap-check", "--in-cluster", "--installation", installation]
    if only:
        for row in rows:
            args += ["--only", row.value]
    if init_sentinel:
        args.append("--init-sentinel")
    return args


def _print_rows(rows: Sequence[CheckRow]) -> None:
    if not rows:
        return
    print(
        TablePayload(
            title=MESSAGES.k8s.table_title_valkey_roadmap_check,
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


def _report(rows: Sequence[CheckRow]) -> int:
    """Print the rows and the verdict, and give the exit status."""
    _print_rows(rows)
    if failed := [row for row in rows if not row.passed]:
        summary = "; ".join(f"{row.check}: {row.result}" for row in failed)
        print_error(
            MESSAGES.k8s.valkey_roadmap_check_failed.format(count=len(failed), summary=summary),
            prefix=False,
        )
    elif rows:
        print_success(MESSAGES.k8s.valkey_roadmap_check_passed.format(count=len(rows)))
    return exit_code(rows)


def _plan(
    context: str | None, rows: Sequence[Row], job_args: Sequence[str] | None
) -> list[PlannedRequest]:
    requests: list[PlannedRequest] = []
    if Row.PERIMETER in rows:
        requests += plan_probe_from_pod(
            namespace=_PROBE_NAMESPACE,
            labels={},
            targets=[_PROBE_TARGET],
            name_prefix=_PROBE_PREFIX,
            context=context,
        )
    if job_args is not None:
        requests += dry_run_job(
            job_args,
            context,
            wait=True,
            start_timeout=DEFAULT_JOB_START_TIMEOUT_SECONDS,
            template=VALKEY_ROADMAP_CHECK_TEMPLATE,
        ).requests
    return requests


def _in_cluster_plan(rows: Sequence[Row], init_sentinel: bool) -> list[PlannedRequest]:
    reads = ", ".join(row.value for row in rows)
    return [
        PlannedRequest(
            method="VALKEY",
            target=f"{JOB_NAMESPACE}/{_STORE}:{_VALKEY_PORT}",
            repeat=reads + (", SET NX sentinel" if init_sentinel else ""),
        )
    ]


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
    in_cluster: Annotated[
        bool,
        typer.Option("--in-cluster", help=HELP.k8s.valkey_roadmap_check_in_cluster),
    ] = False,
    only: Annotated[
        list[Row] | None,
        typer.Option("--only", help=HELP.k8s.valkey_roadmap_check_only),
    ] = None,
    context: Annotated[
        str | None,
        typer.Option("--context", "-c", help=HELP.options.context),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Verify the perimeter, the ACL users, `appendonly`, the clock skew, the shared windows and
    the sentinel of `valkey-roadmap`. On a workstation, the command probes the perimeter from a
    pod of namespace default, and runs the rows of the store in a Job of CronJob
    valkey-roadmap-check, which writes probe keys of the request windows and deletes them. Pass
    `--init-sentinel` to write `roadmap:v1:sentinel` on a new store, only after the owner names
    the write. Exits 0 when each row passes, 75 when the store did not answer, and 1 otherwise."""
    if dry_run:
        set_dry_run(True)
    rows = list(dict.fromkeys(only)) if only else [Row.PERIMETER, *STORE_ROWS]
    store_rows = [row for row in rows if row is not Row.PERIMETER]
    if in_cluster and Row.PERIMETER in rows and only:
        raise typer.BadParameter(
            MESSAGES.k8s.valkey_roadmap_check_in_cluster_perimeter, param_hint="--only"
        )
    if init_sentinel and Row.SENTINEL not in rows:
        raise typer.BadParameter(
            MESSAGES.k8s.valkey_roadmap_check_init_needs_sentinel, param_hint="--only"
        )

    if in_cluster:
        if is_dry_run():
            render_request_plan(
                "devops k8s valkey-roadmap-check would make these calls:",
                _in_cluster_plan(store_rows, init_sentinel),
            )
            return
        rows_seen = run_store_rows(
            _store_clients(), store_rows, installation=installation, init_sentinel=init_sentinel
        )
        raise typer.Exit(_report(rows_seen))

    resolved = resolve_context(context)
    job_args = (
        _job_args(store_rows, bool(only), installation, init_sentinel) if store_rows else None
    )
    if is_dry_run():
        render_request_plan(
            "devops k8s valkey-roadmap-check would make these calls:",
            _plan(resolved, rows, job_args),
            [MESSAGES.k8s.valkey_roadmap_check_dry_run],
        )
        return
    perimeter = [_perimeter(resolved)] if Row.PERIMETER in rows else []
    job_code = 0
    if job_args is not None:
        run = execute_job(
            job_args,
            resolved,
            wait=True,
            start_timeout=DEFAULT_JOB_START_TIMEOUT_SECONDS,
            template=VALKEY_ROADMAP_CHECK_TEMPLATE,
        )
        job_code = 1 if run.exit_code is None else run.exit_code
        if job_code:
            print_error(
                MESSAGES.k8s.valkey_roadmap_check_job_failed.format(name=run.name, code=job_code),
                prefix=False,
            )
    perimeter_code = _report(perimeter)
    raise typer.Exit(1 if perimeter_code else job_code)


__all__ = [
    "STORE_ROWS",
    "CheckRow",
    "Row",
    "StoreClients",
    "exit_code",
    "run_store_rows",
    "valkey_roadmap_check_cmd",
]
