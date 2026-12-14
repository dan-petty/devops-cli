"""CLI application creation helpers with OpenTelemetry command tracing."""

from __future__ import annotations

import functools
import inspect
import os
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path
from typing import Any, TypeVar

import typer
from opentelemetry.semconv.attributes.error_attributes import ErrorTypeValues
from typer._click.core import Context
from typer._click.exceptions import NoArgsIsHelpError, UsageError
from typer.core import TyperCommand, TyperGroup

from devops_cli.config.constants import CONST_HELP_OPTION_NAMES
from devops_cli.exceptions.base import DevOpsCLIError


@dataclass(frozen=True, slots=True)
class CommandRun:
    """The last command that started in a run of a command group: its Click command path, such as
    `devops gh issue view`, which holds the command names and no argument value, and the
    `error.type` of the error that ended it, if one did (#8408)."""

    path: str
    error_type: str | None = None


# `main._delegate` clears it before it runs a command group and reads it for the record of a
# failed command. Each command of an `OTelTyper` app sets it when it starts and when it fails.
COMMAND_RUN: ContextVar[CommandRun | None] = ContextVar("devops_command_run", default=None)


class VerdictExit(typer.Exit):
    """The exit of a command that reports a check result: a blocker, a pending check, a draft or a
    timeout. It is not a command error, so the command metrics record the status `verdict` (#9220).
    """


# `main._delegate` clears it before it runs a command and reads it for the status of
# `devops_cli_command_total`. Click gives `main.py` only the exit code, so each command of an
# `OTelTyper` app sets the status here when it ends (#9220).
COMMAND_STATUS: ContextVar[str | None] = ContextVar("devops_command_status", default=None)


def wrapped_error(error: BaseException) -> BaseException | None:
    """The error that describes how a command ended: `error`, or for an exit the error it wraps.

    An exit, `typer.Exit` or `SystemExit`, holds only its exit code. It wraps the error that the
    command handled: the error that it was raised from or raised while handling. An exit that
    wraps an exit, such as the exit of a command group, gives the error of the inner exit. An exit
    that wraps no error gives None.
    """
    while isinstance(error, (typer.Exit, SystemExit)):
        cause = error.__cause__ or (None if error.__suppress_context__ else error.__context__)
        if cause is None:
            return None
        error = cause
    return error


def error_type(error: BaseException) -> str:
    """The OpenTelemetry `error.type` of an error that ended a command: the name of its class.

    An exit gives the class of the error that it wraps (`wrapped_error`), as the semantic
    conventions let an instrumentation unwrap a wrapper type. An exit with no such error gives
    `_OTHER`, the fallback value of `error.type`.
    """
    cause = wrapped_error(error)
    return ErrorTypeValues.OTHER.value if cause is None else type(cause).__name__


def _subcommand_labels(cmd_name: str, command_path: str | None) -> dict[str, str]:
    """The command group, the sub-command and the caller that
    `devops_cli_subcommand_duration_seconds` is sent by.

    Click's command path, such as `devops pr threads reply`, gives the command group (`pr`) and
    the path below `devops` (`pr threads reply`). Leaf names repeat across groups (`config list`,
    `pr list`), so the dashboard reads the full path (#2700). A command with no group above it
    names itself in both labels. The caller reads the environment, so the process reads it once.
    """
    from devops_cli.telemetry.instruments import caller_label

    caller = caller_label()
    words = (command_path or "").split()[1:]
    if not words:
        return {"command": cmd_name, "sub_command": cmd_name, "caller": caller}
    return {"command": words[0], "sub_command": " ".join(words), "caller": caller}


def _command_status(exc: Exception) -> str:
    """The status of a command that an exception ended: `verdict` for a verdict exit, `usage` for a
    usage error of Typer, `ok` for the exit code 0, else `error` (#9220)."""
    if isinstance(exc, VerdictExit):
        return "verdict"
    if isinstance(exc, typer.TyperException):
        return "usage"
    exit_code = getattr(exc, "exit_code", getattr(exc, "code", None))
    return "ok" if exit_code == 0 else "error"


def _record_cli_success(span_h: Any, cmd_name: str, labels: dict[str, str], dur: float) -> None:
    """Record telemetry attributes, events, and metrics for successful CLI command execution."""
    from devops_cli.telemetry.instruments import SUBCOMMAND_DURATION, emit

    COMMAND_STATUS.set("ok")
    span_h.set_attribute("cli.duration_seconds", dur)
    span_h.set_attribute("cli.status", "ok")
    span_h.add_event(
        "subcommand_completed",
        {"command": cmd_name, "duration_seconds": dur},
    )
    emit(SUBCOMMAND_DURATION, dur, {**labels, "status": "ok"})


def _record_cli_failure(
    span_h: Any, cmd_name: str, labels: dict[str, str], dur: float, exc: Exception
) -> None:
    """Record telemetry attributes, events, and metrics for failed or exiting CLI command."""
    exit_code = getattr(exc, "exit_code", getattr(exc, "code", None))
    status_str = _command_status(exc)
    is_clean_exit = status_str == "ok"
    COMMAND_STATUS.set(status_str)
    span_h.set_attribute("cli.duration_seconds", dur)
    span_h.set_attribute("cli.status", status_str)
    if exit_code is not None:
        span_h.set_attribute("cli.exit_code", exit_code)

    from devops_cli.telemetry.instruments import SUBCOMMAND_DURATION, emit

    if is_clean_exit:
        span_h.add_event(
            "subcommand_completed",
            {"command": cmd_name, "duration_seconds": dur, "exit_code": 0},
        )
        emit(SUBCOMMAND_DURATION, dur, {**labels, "status": "ok"})
    else:
        if isinstance(exc, typer.TyperException):
            # A usage error of Typer, such as `typer.BadParameter`, quotes what the person typed,
            # and an argument can be a credential. The span records its class and no message, as
            # the tracer does (#2024).
            detail = {"error.type": exc.__class__.__name__}
        else:
            # An exit holds only its exit code, so the message is the masked message of the
            # error that the exit wraps. An exit that wraps no error has no message (#9281).
            from devops_cli.security.sanitizer import mask_secrets

            cause = wrapped_error(exc)
            detail = {"error.type": error_type(exc)}
            message = mask_secrets(str(cause)) if cause is not None else ""
            if message:
                detail["error"] = message
                span_h.set_attribute("error.message", message)
        span_h.add_event("subcommand_failed", {"command": cmd_name, **detail})
        emit(SUBCOMMAND_DURATION, dur, {**labels, "status": status_str})


def _execute_traced_cli_command(
    f: Callable[..., Any],
    f_args: tuple[Any, ...],
    f_kwargs: dict[str, Any],
    cmd_name: str,
) -> Any:
    """Execute CLI subcommand wrapped in OpenTelemetry span with telemetry recording.

    The span names the parameters and holds no parameter value, as the command span of
    `main._delegate` does (#1996). Click's command path, such as `devops config set`, names the
    command that runs: it holds the command names and no argument.
    """
    from typer._click.globals import get_current_context

    from devops_cli.telemetry import trace_span

    span_name = f"cli.{cmd_name}"
    start_time = time.perf_counter()
    kwargs_summary = ", ".join(f_kwargs.keys()) if f_kwargs else ""
    func_name = getattr(f, "__qualname__", getattr(f, "__name__", str(f)))
    module_name = getattr(f, "__module__", "")
    attrs: dict[str, Any] = {
        "cli.command": cmd_name,
        "code.function": func_name,
        "code.namespace": module_name,
        "cli.args_count": len(f_args),
        "cli.kwargs_keys": kwargs_summary,
    }
    context = get_current_context(silent=True)
    if context is not None:
        attrs["cli.command_path"] = context.command_path
    labels = _subcommand_labels(cmd_name, context.command_path if context is not None else None)
    run = CommandRun(context.command_path if context is not None else cmd_name)
    COMMAND_RUN.set(run)
    with trace_span(span_name, attributes=attrs) as span_h:
        span_h.add_event("subcommand_started", {"command": cmd_name})
        try:
            res = f(*f_args, **f_kwargs)
            _record_cli_success(span_h, cmd_name, labels, time.perf_counter() - start_time)
            return res
        except Exception as exc:
            COMMAND_RUN.set(CommandRun(run.path, error_type(exc)))
            _record_cli_failure(span_h, cmd_name, labels, time.perf_counter() - start_time, exc)
            raise
        except BaseException as exc:
            # A `KeyboardInterrupt` or a `SystemExit` is not an `Exception`. Typer turns the
            # interrupt into the exit code 130 and drops the error, so the record of the failed
            # command reads its class here (#8408).
            COMMAND_RUN.set(CommandRun(run.path, error_type(exc)))
            raise


_CommandFunc = TypeVar("_CommandFunc", bound=Callable[..., Any])


def _handle_lazy_proxy_dry_run(target: str, cmd_name: str, args: list[str]) -> None:
    """Handle delegated command proxy routing under dry-run mode."""
    own_args = args[: args.index("--")] if "--" in args else args
    from devops_cli.main import _delegate

    mod_path, _, _ = target.partition(":")
    if any(a in ("-h", "--help") for a in own_args):
        _delegate(mod_path, cmd_name, args)
        return

    require_working_directory()

    from devops_cli.core.command_resolver import resolve_proxy_dry_run

    # A usage error goes on to the root group, which records it and shows it as Typer does (#4839).
    declares_dry_run, forwarded_args = resolve_proxy_dry_run(mod_path, cmd_name, args)

    if declares_dry_run and forwarded_args is not None:
        _delegate(mod_path, cmd_name, forwarded_args)
        return

    from devops_cli.output import print_dry_run_command

    print_dry_run_command(["devops", cmd_name, *args], delegated=True)


@contextmanager
def _tagged_parse_errors(ctx: Context) -> Iterator[None]:
    """Mark a usage error of the parse of `ctx` with its command path, and a plain `UsageError`
    there as an extra argument. The parser raises some errors with no context, and Click then
    gives them the context of the parent group."""
    try:
        yield
    except UsageError as error:
        from devops_cli.telemetry.usage_errors import tag_parse_error

        tag_parse_error(error, ctx.command_path)
        raise


_LAST_USAGE_HINT: ContextVar[str | None] = ContextVar("devops_usage_hint", default=None)
_HELP_RECORDED: ContextVar[bool | None] = ContextVar("devops_help_recorded", default=None)


def _use_rich_help() -> bool:
    """Whether Typer Rich formatting applies to this CLI invocation (#5450).

    Explicit `TYPER_USE_RICH` always wins; otherwise agent callers get plain Click output while
    person and CI callers keep Rich boxes.
    """
    if "TYPER_USE_RICH" in os.environ:
        return os.environ["TYPER_USE_RICH"].strip().lower() not in {"0", "false", "no", "off", ""}
    from devops_cli.core.caller import is_agent_caller

    return not is_agent_caller()


def _record_help_once(ctx: Context) -> None:
    """Count at most one help request per root CLI invocation (#5450)."""
    if _HELP_RECORDED.get() is False:
        _HELP_RECORDED.set(True)
        from devops_cli.telemetry.usage_errors import record_help_request

        record_help_request(ctx.command_path)


def _first_paragraph_help(cmd: Any) -> str:
    """Return the full first paragraph of a command help string without sentence or width cuts."""
    raw = getattr(cmd, "short_help", None) or getattr(cmd, "help", None) or ""
    if not raw:
        text = ""
    else:
        first_para = inspect.cleandoc(raw).split("\n\n")[0]
        text = " ".join(line.strip() for line in first_para.splitlines() if line.strip())
    if getattr(cmd, "deprecated", False):
        dep = (
            f"(DEPRECATED: {cmd.deprecated})" if isinstance(cmd.deprecated, str) else "(DEPRECATED)"
        )
        text = f"{text} {dep}".strip()
    return text


def _rich_markup_mode(cmd: Any) -> Any:
    """Return `rich_markup_mode` when Rich help applies, else None."""
    markup_mode = getattr(cmd, "rich_markup_mode", None)
    if _use_rich_help() and markup_mode is not None:
        return markup_mode
    return None


class UsageTaggedCommand(TyperCommand):
    """A command that marks a usage error of its parse with its command path, and an extra
    argument as such: Click raises a plain `UsageError` for it."""

    def parse_args(self, ctx: Context, args: list[str]) -> list[str]:
        ctx.meta["devops_cli_raw_args"] = tuple(args)
        with _tagged_parse_errors(ctx):
            return super().parse_args(ctx, args)

    def format_help(self, ctx: Context, formatter: Any) -> None:
        _record_help_once(ctx)
        if (markup_mode := _rich_markup_mode(self)) is not None:
            from typer import rich_utils

            rich_utils.rich_format_help(obj=self, ctx=ctx, markup_mode=markup_mode)
            return
        super().format_help(ctx, formatter)


class UsageTaggedGroup(TyperGroup):
    """A command group that marks a usage error of its parse with its command path, and an
    unknown command word as such, with the typed word: Click raises a plain `UsageError` for
    it."""

    def parse_args(self, ctx: Context, args: list[str]) -> list[str]:
        ctx.meta["devops_cli_raw_args"] = tuple(args)
        with _tagged_parse_errors(ctx):
            return super().parse_args(ctx, args)

    def resolve_command(
        self, ctx: Context, args: list[str]
    ) -> tuple[str | None, Any | None, list[str]]:
        try:
            return super().resolve_command(ctx, args)
        except UsageError as error:
            if type(error) is UsageError and args:
                from devops_cli.telemetry.usage_errors import tag_unknown_command

                tag_unknown_command(error, args[0], self.commands)
            raise

    def format_help(self, ctx: Context, formatter: Any) -> None:
        # Group help keeps fast zero-telemetry dispatch so root `--help`, `gh --help`, and
        # `workspace --help` stay free of Pydantic and OTel SDK startup overhead (#5450).
        if (markup_mode := _rich_markup_mode(self)) is not None:
            from typer import rich_utils

            rich_utils.rich_format_help(obj=self, ctx=ctx, markup_mode=markup_mode)
            return
        super().format_help(ctx, formatter)

    def format_commands(self, ctx: Context, formatter: Any) -> None:
        import textwrap

        rows = [
            (subcommand, _first_paragraph_help(cmd))
            for subcommand in self.list_commands(ctx)
            if (cmd := self.get_command(ctx, subcommand)) is not None and not cmd.hidden
        ]
        if not rows:
            return
        col_max = max(len(name) for name, _ in rows)
        col_spacing = 2
        indent = " " * (formatter.current_indent + 2)
        desc_indent = " " * (formatter.current_indent + 2 + col_max + col_spacing)
        desc_width = max(formatter.width - len(desc_indent), 20)
        with formatter.section("Commands"):
            for name, desc in rows:
                wrapped = textwrap.wrap(
                    desc,
                    width=desc_width,
                    break_long_words=False,
                    break_on_hyphens=False,
                ) or [""]
                pad = " " * (col_max - len(name) + col_spacing)
                formatter.write(f"{indent}{name}{pad}{wrapped[0]}\n")
                for line in wrapped[1:]:
                    formatter.write(f"{desc_indent}{line}\n")


class UsageRecordingGroup(UsageTaggedGroup):
    """The root group of the CLI. It records each usage error of the command line, also of a
    help query, a dry run and an MCP tool, and raises it again, so Typer shows the same error box
    with exit code 2 (#4839). A request for help with no arguments is not an error."""

    def main(
        self,
        args: Sequence[str] | None = None,
        prog_name: str | None = None,
        complete_var: str | None = None,
        standalone_mode: bool = True,
        windows_expand_args: bool = True,
        **extra: Any,
    ) -> Any:
        import typer.core as typer_core

        hint_token = _LAST_USAGE_HINT.set(None)
        help_token = _HELP_RECORDED.set(False)
        prev_has_rich = typer_core.HAS_RICH
        typer_core.HAS_RICH = _use_rich_help()
        try:
            return super().main(
                args=args,
                prog_name=prog_name,
                complete_var=complete_var,
                standalone_mode=standalone_mode,
                windows_expand_args=windows_expand_args,
                **extra,
            )
        except SystemExit:
            if standalone_mode and (hint := _LAST_USAGE_HINT.get()) is not None:
                from typer._click import echo

                echo(hint, err=True)
            raise
        finally:
            typer_core.HAS_RICH = prev_has_rich
            _HELP_RECORDED.reset(help_token)
            _LAST_USAGE_HINT.reset(hint_token)

    def make_context(
        self, info_name: str | None, args: list[str], parent: Context | None = None, **extra: Any
    ) -> Context:
        with _recorded_usage_errors():
            return super().make_context(info_name, args, parent=parent, **extra)

    def invoke(self, ctx: Context) -> Any:
        with _recorded_usage_errors():
            return super().invoke(ctx)


@contextmanager
def _recorded_usage_errors() -> Iterator[None]:
    try:
        yield
    except UsageError as error:
        if not isinstance(error, NoArgsIsHelpError):
            from devops_cli.core.usage_hints import (
                enrich_error_for_display,
                prepare_usage_error,
            )
            from devops_cli.telemetry.usage_errors import record_usage_error

            hint = prepare_usage_error(error)
            _LAST_USAGE_HINT.set(hint)
            record_usage_error(error, hinted=hint is not None)
            enrich_error_for_display(error)
        raise


class OTelTyper(typer.Typer):
    """Subclass of Typer that wraps every registered command in an OpenTelemetry trace span and supports lazy string module paths.

    It is the one exit seam of the CLI (#2487): each of its commands and callbacks reports a
    `DevOpsCLIError` that it raises as `_report_devops_error` does, without a traceback.
    """

    def add_typer(
        self,
        typer_instance: typer.Typer | str,
        *args: Any,
        name: str | None = None,
        help: str | None = None,
        **kwargs: Any,
    ) -> Any:
        """Register a sub-typer, supporting both eager Typer instances and lazy string paths ('pkg.mod:app')."""
        if isinstance(typer_instance, str):
            target = typer_instance
            cmd_name = name or target.rpartition(".")[2].partition(":")[0]
            help_text = help or ""

            def _lazy_proxy(ctx: typer.Context) -> None:
                from devops_cli.dry_run import is_dry_run

                with _report_devops_error():
                    if is_dry_run():
                        _handle_lazy_proxy_dry_run(target, cmd_name, list(ctx.args))
                        return

                    from devops_cli.main import _delegate

                    mod_path, _, _ = target.partition(":")
                    _delegate(mod_path, cmd_name, list(ctx.args))

            setattr(_lazy_proxy, "target", target)

            # Interspersed parsing would consume a `--` while collecting the extra arguments,
            # and the delegated command would then parse what followed it as options (#980).
            super().command(
                name=cmd_name,
                help=help_text,
                add_help_option=False,
                context_settings={
                    "allow_extra_args": True,
                    "allow_interspersed_args": False,
                    "ignore_unknown_options": True,
                },
            )(_lazy_proxy)

            return None
        resolved_help = typer_instance.info.help if help is None else help
        return super().add_typer(typer_instance, *args, name=name, help=resolved_help, **kwargs)

    def command(self, *args: Any, **kwargs: Any) -> Callable[[_CommandFunc], _CommandFunc]:
        if kwargs.get("cls") is None:
            kwargs["cls"] = UsageTaggedCommand
        decorator = super().command(*args, **kwargs)

        def wrapper(f: _CommandFunc) -> _CommandFunc:
            cmd_name = kwargs.get("name") or getattr(f, "__name__", "command").replace("_", "-")

            @functools.wraps(f)
            def traced_fn(*f_args: Any, **f_kwargs: Any) -> Any:
                with _report_devops_error():
                    require_working_directory()
                    return _execute_traced_cli_command(f, f_args, f_kwargs, cmd_name)

            decorator(traced_fn)
            return f

        return wrapper

    def callback(self, *args: Any, **kwargs: Any) -> Callable[[_CommandFunc], _CommandFunc]:
        decorator = super().callback(*args, **kwargs)

        def wrapper(f: _CommandFunc) -> _CommandFunc:
            # A callback with `invoke_without_command=True` is the body of its command, and a run
            # with no sub-command sends the point of `devops_cli_subcommand_duration_seconds`
            # (#5192). A run with a sub-command leaves the point to that command, so the group
            # and the sub-command do not both count it.
            @functools.wraps(f)
            def reported_fn(*f_args: Any, **f_kwargs: Any) -> Any:
                from typer._click.globals import get_current_context

                with _report_devops_error():
                    context = (
                        f_args[0]
                        if f_args and isinstance(f_args[0], typer.Context)
                        else get_current_context(silent=True)
                    )
                    if context is not None and context.invoked_subcommand is not None:
                        return f(*f_args, **f_kwargs)
                    require_working_directory()
                    name = (
                        context.info_name
                        if context is not None
                        else getattr(f, "__name__", "group")
                    )
                    return _execute_traced_cli_command(f, f_args, f_kwargs, str(name))

            decorator(reported_fn)
            return f

        return wrapper


def new_typer(**kwargs: Any) -> OTelTyper:
    """Create an OTel-instrumented Typer app with consistent help option names, whose group marks
    an unknown command word (`UsageTaggedGroup`)."""
    if kwargs.get("cls") is None:
        kwargs["cls"] = UsageTaggedGroup
    context_settings = dict(kwargs.pop("context_settings", {}))
    context_settings.setdefault("help_option_names", list(CONST_HELP_OPTION_NAMES))
    return OTelTyper(context_settings=context_settings, **kwargs)


def repo_label(repo_dir: Path) -> str:
    """Return the "<group>/<repo>" display label for a cloned repository directory."""
    return f"{repo_dir.parent.name}/{repo_dir.name}"


def require_working_directory() -> None:
    """Raise a `DevOpsCLIError` when the working directory of the process no longer exists (#2531)."""
    try:
        os.getcwd()
    except FileNotFoundError:
        raise DevOpsCLIError(
            "The working directory does not exist. Change to a directory that exists and run the command again."
        ) from None


@contextmanager
def _report_devops_error() -> Iterator[None]:
    """Report a `DevOpsCLIError` raised in the block as the command's error and exit with its status.

    The error's own message is the report, printed without a traceback and with any Rich markup
    in it escaped, since it can quote a remote service's reply.
    """
    try:
        yield
    except DevOpsCLIError as exc:
        from devops_cli.output import print_error

        print_error(exc.message, safe=True)
        raise typer.Exit(exc.exit_code) from exc
