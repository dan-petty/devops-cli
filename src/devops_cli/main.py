"""DevOps CLI entry point with lazy command delegation."""

from __future__ import annotations

import atexit
import contextlib
import logging
import sys
import time
import traceback
from importlib import import_module
from typing import Final, NamedTuple

import typer
from opentelemetry.semconv.attributes.error_attributes import ErrorTypeValues

from devops_cli import __version__
from devops_cli.config.constants import (
    CONST_CLI_ROOT_LEVEL_COMMANDS,
    CONST_COMMAND_RESULT_LOGGER,
    CONST_EXIT_FAILURE,
    CONST_REVIEW_COMMAND_WORDS,
)
from devops_cli.core.caller import runs_in_cluster
from devops_cli.core.cli import (
    COMMAND_RUN,
    COMMAND_STATUS,
    UsageRecordingGroup,
    error_type,
    new_typer,
    require_working_directory,
)
from devops_cli.dry_run import dry_run_requested_by_environment, is_dry_run, set_dry_run
from devops_cli.lang import HELP

_timing: dict[str, float] = {}

# The one record of a failed command (#8408). The root logger stays at WARNING, so this logger
# takes INFO for the record of a command that reported its own failure.
_RESULT_LOG = logging.getLogger(CONST_COMMAND_RESULT_LOGGER)
_RESULT_LOG.setLevel(logging.INFO)


def reset_timing() -> None:
    """Clear recorded CLI invocation start timestamps."""
    _timing.clear()


def print_elapsed() -> None:
    """Write the elapsed time of the run to stderr, and only when stderr is a terminal.

    An agent tool captures stdout and stderr together, so the line put a `2>&1` JSON pipe after
    the JSON and the parser failed (#5448). `isatty` reads the stderr descriptor itself, so
    `FORCE_COLOR` and `TTY_COMPATIBLE` cannot make a pipe look like a terminal.
    """
    if "start" not in _timing or not sys.stderr.isatty():
        return
    elapsed = time.monotonic() - _timing["start"]
    from devops_cli.output import format_duration, print_muted

    print_muted(f"Elapsed: {format_duration(elapsed)}", to_stderr=True)


atexit.register(print_elapsed)

# command -> (module path, help text)
_COMMAND_SPECS: Final[dict[str, tuple[str, str]]] = {
    "repos": ("devops_cli.commands.repos", HELP.repos.app),
    "ssh": ("devops_cli.commands.ssh", HELP.ssh.app),
    "branches": ("devops_cli.commands.branches", HELP.branches.app),
    "devcontainer": ("devops_cli.commands.devcontainer", HELP.devcontainer.app),
    "workspace": ("devops_cli.commands.workspace", HELP.workspace.app),
    "openspec": ("devops_cli.commands.openspec", HELP.openspec.app),
    "new": ("devops_cli.commands.new", HELP.new.app),
    "design": ("devops_cli.commands.design", HELP.design.app),
    "k8s": ("devops_cli.commands.k8s", HELP.k8s.app),
    "kustomize": ("devops_cli.commands.kustomize", HELP.kustomize.app),
    "docker": ("devops_cli.commands.docker", HELP.docker.app),
    "grafana": ("devops_cli.commands.grafana", HELP.grafana.app),
    "prometheus": ("devops_cli.commands.prometheus", HELP.prometheus.app),
    "argo": ("devops_cli.commands.argo", HELP.argo.app),
    "config": ("devops_cli.commands.config", HELP.config.app),
    "uv": ("devops_cli.commands.uv", HELP.uv.app),
    "scan": ("devops_cli.commands.scan", HELP.scan.app),
    "ai": ("devops_cli.commands.ai", HELP.ai.app),
    "review": ("devops_cli.commands.review", HELP.review.app),
    "mcp": ("devops_cli.commands.mcp", HELP.mcp.app),
    "docs": ("devops_cli.commands.docs", HELP.docs.app),
    "roadmap": ("devops_cli.commands.roadmap", HELP.roadmap.app),
    "pr": ("devops_cli.commands.pr", HELP.pr.app),
    "gh": ("devops_cli.commands.gh", HELP.gh.app),
    "tf": ("devops_cli.commands.tf", HELP.tf.app),
    "infra": ("devops_cli.commands.infra", HELP.infra.app),
    "tls": ("devops_cli.commands.tls", HELP.tls.app),
    "telemetry": ("devops_cli.commands.telemetry", HELP.telemetry.app),
    "cloudflare": ("devops_cli.commands.cloudflare", HELP.cloudflare.app),
    "serve": ("devops_cli.commands.serve", HELP.serve.app),
    "test": ("devops_cli.commands.test_cmd", HELP.test.app),
    "pipeline": ("devops_cli.commands.pipeline", HELP.pipeline.app),
    "vault": ("devops_cli.commands.vault", "Enterprise HashiCorp Vault secret broker"),
    "valkey": ("devops_cli.commands.valkey", "Valkey workstation caching and in-memory data store"),
    "sandbox": ("devops_cli.commands.sandbox", HELP.sandbox.app),
    "dashboard": ("devops_cli.commands.dashboard", HELP.dashboard.app),
    "tui": ("devops_cli.commands.dashboard", "Interactive terminal UI dashboard (alias)"),
    "status": (
        "devops_cli.commands.status_cmd",
        "Inspect published operational status of upstream platforms (GitHub, Cloudflare)",
    ),
    "survey": ("devops_cli.commands.survey", HELP.survey.app),
    "research": ("devops_cli.commands.research", HELP.research.app),
    "store": ("devops_cli.commands.store", HELP.store.group_help),
    "brain": ("devops_cli.commands.brain", HELP.brain.app),
}


app = new_typer(
    name="devops",
    cls=UsageRecordingGroup,
    help=HELP.main.app,
    no_args_is_help=True,
    rich_markup_mode="rich",
)


def _runs_a_review(command_name: str, args: list[str]) -> bool:
    """Whether the command line runs a review: a command under `devops review`, `devops ai review`
    or `devops roadmap review`. `devops ai` and `devops roadmap` take no option with a value, so
    the first word that is not an option names the subcommand."""
    subcommand = next((arg for arg in args if not arg.startswith("-")), "")
    return not CONST_REVIEW_COMMAND_WORDS.isdisjoint({(command_name,), (command_name, subcommand)})


class _Failure(NamedTuple):
    """What the exit seam reports for an exception that escaped a command."""

    exit_code: int
    message: str
    unhandled: BaseException | None
    """The exception to log with its traceback, or None when the failure is no fault of devops-cli."""


def _failure_of(exc: Exception) -> _Failure:
    """The exit code, the message and the log verdict of an exception that escaped a command.

    A person who declines a prompt (`typer.confirm(..., abort=True)`, or the end of the input)
    raises `typer.Abort`, a `RuntimeError`. The person ends the command, so it is a reported
    failure with exit code 1 and no traceback, as a command that exits with its own code is
    (#8410). A `DevOpsCLIError` gives its own code and message; any other exception is an
    `UnexpectedError`.
    """
    from devops_cli.exceptions.base import DevOpsCLIError, UnexpectedError
    from devops_cli.lang import MESSAGES

    if isinstance(exc, typer.Abort):
        return _Failure(CONST_EXIT_FAILURE, MESSAGES.messages.command_declined, None)
    err = (
        exc
        if isinstance(exc, DevOpsCLIError)
        else UnexpectedError(f"{UnexpectedError.error_code}: {exc}")
    )
    return _Failure(err.exit_code, err.message, exc)


def _print_unexpected_traceback(unhandled: BaseException | None) -> None:
    """Write the masked traceback of an unexpected exception to stderr in a cluster pod (#9842)."""
    if unhandled is None or not runs_in_cluster():
        return
    from devops_cli.exceptions.base import DevOpsCLIError

    if isinstance(unhandled, DevOpsCLIError):
        return
    from devops_cli.output.console import write_stderr

    write_stderr("".join(traceback.format_exception(unhandled)))


def _run_error_type() -> str:
    """The `error.type` that the command run recorded (#8408), else `_OTHER`."""
    run = COMMAND_RUN.get()
    return (run.error_type if run is not None else None) or ErrorTypeValues.OTHER.value


def _log_failed_command(
    command_name: str,
    exit_code: int,
    error: str | None = None,
    unhandled: BaseException | None = None,
) -> None:
    """Log the one record of a command that ended with a non-zero exit code (#8408).

    The record names the Click command path of the last command that started, such as
    `devops gh issue view`, or the command group when none started. The path holds no argument
    value, as the command span does (#1996). The record also holds the exit code, the `error.type`
    of the error (`error`, else the one that the command run recorded) and the trace id of the
    command span. A command that reported its own failure, such as `gh issue view` of a missing
    issue, gives an INFO record: its caller has the error and the exit code, and nobody must act
    on the record. An exception that no command handled gives an ERROR record with its traceback:
    devops-cli has a fault to fix. `stacklevel` names `_delegate` as the function of the record.
    """
    run = COMMAND_RUN.get()
    path = run.path if run is not None else f"devops {command_name}"
    kind = error or _run_error_type()
    _RESULT_LOG.log(
        logging.INFO if unhandled is None else logging.ERROR,
        "Command '%s' failed with exit code %s (%s)",
        path,
        exit_code,
        kind,
        exc_info=unhandled,
        stacklevel=2,
        extra={
            "cli.command": command_name,
            "cli.command_path": path,
            "cli.exit_code": exit_code,
            "error.type": kind,
        },
    )


def _count_command(command_name: str, status: str, severity: str) -> None:
    """Count one finished command, after the zero sample of its label set in a cluster pod.

    The SDK gives the label set the time of the count as its start time, and the flush of
    `_delegate` follows in the same millisecond, so Prometheus writes no created-timestamp
    zero sample and `increase()` loses the count (#6425). `prime_counter` exports a point of
    the value 0 first.
    """
    from devops_cli.telemetry.instruments import COMMAND_TOTAL, emit, prime_counter
    from devops_cli.telemetry.sigterm_export import command_labels

    labels = command_labels(command_name, status, severity)
    if runs_in_cluster():
        prime_counter(COMMAND_TOTAL, [labels])
    emit(COMMAND_TOTAL, 1.0, labels)


def _record_command_exit(
    command_name: str, status: str, duration: float, severity: str | None = None
) -> None:
    """Count and time one finished command, unless the SIGTERM handler recorded that exit (#9219).
    A signal that came while this function counts waits for the two points and runs after them
    (#9487). `severity` is the severity of a failure; a command that did not fail gets `ok`, or
    `warning` when the run logged a record at WARNING (#10631)."""
    from devops_cli.telemetry.instruments import COMMAND_DURATION, emit
    from devops_cli.telemetry.logging_bridge import warning_count
    from devops_cli.telemetry.severity import run_severity
    from devops_cli.telemetry.sigterm_export import (
        claim_command_exit,
        run_deferred_sigterm,
    )

    try:
        if not claim_command_exit():
            return
        _count_command(
            command_name, status, severity or run_severity(warnings=warning_count()).value
        )
        emit(COMMAND_DURATION, duration, {"command": command_name})
    finally:
        run_deferred_sigterm()


def _exit_severity(status: str) -> str | None:
    """The severity of a command that reported its own end, or None when it did not fail.

    A command that ends with `ok` or `verdict` did not fail: `_record_command_exit` gives it `ok`,
    or `warning` when the run logged a record at WARNING. Any other status is a failure that the
    command reported itself, a usage error or an exit it printed, which is a handled error
    (#10631).
    """
    from devops_cli.telemetry.severity import Severity

    return None if status in ("ok", "verdict") else Severity.HANDLED_ERROR.value


def _failure_severity(exc: Exception) -> str:
    """The severity of an exception that escaped a command: a `DevOpsCLIError` is a designed
    failure and a declined prompt is the person's choice, so both are handled; any other exception
    is unhandled (#10631)."""
    from devops_cli.exceptions.base import DevOpsCLIError
    from devops_cli.telemetry.severity import run_severity

    return run_severity(handled=isinstance(exc, DevOpsCLIError | typer.Abort)).value


def _exit_status(exit_code: int) -> str:
    """The status of a command exit: the status that the command recorded (`ok`, `verdict` or
    `usage`), else `ok` for the exit code 0 and `error` otherwise (#9220)."""
    status = COMMAND_STATUS.get()
    if status is not None:
        return status
    return "ok" if exit_code == 0 else "error"


def _delegate(module_path: str, command_name: str, args: list[str]) -> None:
    # Fast dispatch for help queries skips devops_cli.telemetry and the tracer span.
    # Arguments after `--` belong to a passed-through command (`devops k8s run-job -- review
    # --help` runs a Job), so a help flag there is not a help query and the exit code counts.
    own_args = args[: args.index("--")] if "--" in args else args
    is_help_query = any(a in ("-h", "--help") for a in own_args)
    if not is_help_query:
        # A module can read the working directory when it loads, so the check comes first (#2531).
        require_working_directory()

    start_time = time.perf_counter()
    module = import_module(module_path)
    module_app = module.app
    command = typer.main.get_command(module_app)

    is_root_level = command_name in CONST_CLI_ROOT_LEVEL_COMMANDS
    effective_args = [command_name, *args] if is_root_level else list(args)

    prog = "devops" if is_root_level else f"devops {command_name}"

    if is_help_query:
        command.main(
            args=effective_args,
            prog_name=prog,
            standalone_mode=False,
        )
        return

    from devops_cli.core.untrusted_trees import reading_untrusted_trees
    from devops_cli.telemetry import trace_span
    from devops_cli.telemetry.logging_bridge import end_warning_count, start_warning_count
    from devops_cli.telemetry.sigterm_export import (
        clear_command_in_flight,
        record_command_in_flight,
    )

    # The SIGTERM handler reaches the instruments through `sys.modules`, so the module must be
    # loaded before the command runs (#9219). A command that emits no metric loads it here.
    import_module("devops_cli.telemetry.instruments")

    # A review reads a tree devops-cli does not own, so it takes no project config from the
    # repository it starts in, unless that is devops-cli's own repository (#972). The rule holds
    # before the span below opens, since opening it builds the process's tracer from the config:
    # a project layer read there would name the endpoint every span of the review is exported to.
    rule = (
        reading_untrusted_trees()
        if _runs_a_review(command_name, args)
        else contextlib.nullcontext()
    )
    # The span holds the number of arguments and no argument value: an argument can be a
    # credential (`devops config set <key> <value>`), and the span goes to the trace backend.
    # OpenTelemetry gives `process.command_args` as Opt-In for this reason (#1996).
    with (
        rule,
        trace_span(
            f"cli.{command_name}",
            attributes={
                "cli.command": command_name,
                "code.function": command_name,
                "code.namespace": module_path,
                "cli.args_count": len(effective_args),
                "cli.module": module_path,
                "cli.version": __version__,
                "cli.is_dry_run": is_dry_run(),
            },
        ) as span_h,
    ):
        span_h.add_event("command_delegated", {"command": command_name, "module": module_path})
        run_token = COMMAND_RUN.set(None)
        # Click gives only the exit code of a command, so the command records its own status here
        # and this one reads it for the span and the command total (#9220).
        status_token = COMMAND_STATUS.set(None)
        warnings_token = start_warning_count()
        try:
            record_command_in_flight(command_name, start_time, span_h)
            result = command.main(
                args=effective_args,
                prog_name=prog,
                standalone_mode=False,
            )
            dur = time.perf_counter() - start_time
            exit_code = result if isinstance(result, int) else 0
            status = _exit_status(exit_code)
            span_h.set_attribute("cli.exit_code", exit_code)
            span_h.set_attribute("cli.duration_seconds", dur)
            span_h.set_attribute("cli.status", status)
            span_h.add_event(
                "command_completed",
                {"command": command_name, "exit_code": exit_code, "duration_seconds": dur},
            )
            _record_command_exit(command_name, status, dur, _exit_severity(status))
        except typer.TyperException as exc:
            # Typer has its own copy of Click, and its usage errors (`UsageError`, `BadParameter`,
            # `NoSuchOption`) come from `typer.TyperException`, not from `click.ClickException`.
            # Their message quotes what the person typed, such as "Got unexpected extra argument
            # (<value>)", so the span records the class and the exit code of the error and not
            # the message (#2024). The root app shows the error box of Typer for the error, and
            # records it as `cli_usage_error`, so the command logs no record of its own (#4839).
            dur = time.perf_counter() - start_time
            span_h.set_attribute("cli.exit_code", exc.exit_code)
            span_h.set_attribute("cli.duration_seconds", dur)
            span_h.set_attribute("cli.status", "usage")
            span_h.add_event(
                "command_failed",
                {
                    "command": command_name,
                    "error.type": exc.__class__.__name__,
                    "exit_code": exc.exit_code,
                },
            )
            _record_command_exit(command_name, "usage", dur, _exit_severity("usage"))
            raise
        except SystemExit as exc:
            dur = time.perf_counter() - start_time
            code = exc.code if isinstance(exc.code, int) else 1
            status = _exit_status(code)
            span_h.set_attribute("cli.exit_code", code)
            span_h.set_attribute("cli.duration_seconds", dur)
            span_h.set_attribute("cli.status", status)
            span_h.add_event(
                "command_exited",
                {"command": command_name, "exit_code": code, "duration_seconds": dur},
            )
            _record_command_exit(command_name, status, dur, _exit_severity(status))
            if code != 0:
                _log_failed_command(command_name, code, error_type(exc))
            raise typer.Exit(code) from exc
        except Exception as exc:
            if isinstance(exc, typer.Exit):
                raise
            from devops_cli.output import print_error

            failure = _failure_of(exc)
            dur = time.perf_counter() - start_time
            span_h.set_attribute("cli.exit_code", failure.exit_code)
            span_h.set_attribute("cli.duration_seconds", dur)
            span_h.set_attribute("cli.status", "error")
            span_h.add_event(
                "command_failed",
                {
                    "command": command_name,
                    "error.type": exc.__class__.__name__,
                    "exit_code": failure.exit_code,
                },
            )
            _record_command_exit(command_name, "error", dur, _failure_severity(exc))
            _log_failed_command(
                command_name, failure.exit_code, error_type(exc), unhandled=failure.unhandled
            )
            print_error(failure.message, safe=True)
            _print_unexpected_traceback(failure.unhandled)
            raise typer.Exit(failure.exit_code) from exc
        else:
            # The command already reported its failure and the span and metrics above hold its
            # exit code. Raised inside the `try`, this exit fell into `except Exception`, which
            # counted the command a second time and logged the exit with a traceback (#1468).
            # Click gives the exit code and drops the error, so the span takes the class of the
            # error from the command run, as the record does (#9281).
            if exit_code != 0:
                span_h.set_attribute("error.type", _run_error_type())
                _log_failed_command(command_name, exit_code)
                raise typer.Exit(exit_code)
        finally:
            clear_command_in_flight()
            COMMAND_RUN.reset(run_token)
            COMMAND_STATUS.reset(status_token)
            end_warning_count(warnings_token)
            from devops_cli.telemetry.tracer import get_tracer

            get_tracer().flush()


for _name, (_module_path, _help) in _COMMAND_SPECS.items():
    app.add_typer(f"{_module_path}:app", name=_name, help=_help)


def _version_callback(value: bool) -> None:
    if value:
        from devops_cli.output import get_console

        get_console().print(f"devops-cli [bold][status.ok]{__version__}[/status.ok][/bold]")
        raise typer.Exit()


@app.callback()
def main(
    ctx: typer.Context,
    version: bool = typer.Option(
        False,
        "--version",
        "-v",
        callback=_version_callback,
        is_eager=True,
        help=HELP.main.version,
    ),
    dry_run: bool = typer.Option(
        False,
        "--dry-run",
        help=HELP.main.dry_run,
    ),
) -> None:
    """DevOps CLI — manage repos, SSH keys, Kubernetes, and more."""
    _timing["start"] = time.monotonic()
    # The flag turns dry-run on; its absence must not turn off a `DEVOPS_CLI_DRY_RUN`
    # the caller exported. `set_dry_run(False)` clears that variable, so every invocation
    # without the flag discarded it -- a wrapper or CI job that exported it got a live run
    # and no indication that its request had been dropped. A flag set by an earlier
    # invocation in this process is a different thing and is still cleared, or one
    # `--dry-run` would latch for the life of the process.
    requested = dry_run or dry_run_requested_by_environment()
    set_dry_run(requested)
    ctx.obj = {"dry_run": requested}
