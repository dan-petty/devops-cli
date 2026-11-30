"""Project testing, validation, and code quality checks with async concurrent execution."""

from __future__ import annotations

import asyncio
import contextlib
import functools
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Awaitable, Callable, Iterator, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Any, Final

import typer
from pydantic import BaseModel, ConfigDict, Field

from devops_cli.config.commands import (
    build_osv_audit_cmd,
)
from devops_cli.config.constants import (
    CONST_AST_GREP_SCAN_ARGS,
    CONST_BANDIT_INI_NAME,
    CONST_CI_CHECK_ROW_NAMES,
    CONST_CI_RUN_STOP_SIGNAL_NAMES,
    CONST_CI_SHARD_JUNIT_PATH,
    CONST_CI_SHARD_SUMMARY_CHARS,
    CONST_CI_SLOWEST_TESTS_SHOWN,
    CONST_CI_SUBCOMMAND_SHOWS_HELP_META_KEY,
    CONST_CI_TEST_BUDGET_SECONDS,
    CONST_CI_TEST_DURATIONS_PATH,
    CONST_CI_TEST_JOB_NAME,
    CONST_CI_WORKFLOW_FILE,
    CONST_EXIT_CANCELLED,
    CONST_EXIT_FAILURE,
    CONST_GATE_ROW_SCRIPT,
    CONST_GIT_MAIN_BRANCH,
    CONST_PYPROJECT_FILENAME,
    CONST_SOURCE_ROOT_DIR,
    CONST_TESTS_ROOT_DIR,
    CONST_TOOL_PRLIMIT_BINARY,
    CONST_TOOL_SANDBOX_CHECK_TIMEOUT_SECONDS,
)
from devops_cli.config.defaults import (
    DEFAULT_BANDIT_SEVERITY,
    DEFAULT_CI_BANDIT_NICENESS,
    DEFAULT_CI_COVERAGE_INDEX_TIMEOUT_SECONDS,
    DEFAULT_CI_JOB_TIME_MAX_RUNS,
    DEFAULT_CI_JOB_TIME_RUNS,
    DEFAULT_CI_MUTATE_TIMEOUT_SECONDS,
    DEFAULT_CI_TEST_COLLECTION_TIMEOUT_SECONDS,
    DEFAULT_CI_TEST_NARROWED_WORKERS,
    DEFAULT_CI_TEST_REPEAT_RUNS,
    DEFAULT_CI_TEST_SERIAL_MAX_FILES,
    DEFAULT_CI_TEST_SERIAL_MAX_TESTS,
    DEFAULT_CI_TEST_SHARD_TIMEOUT_SECONDS,
    DEFAULT_PYTHON_VERSION,
    DEFAULT_SUBPROCESS_TIMEOUT_SECONDS,
)
from devops_cli.core import clock
from devops_cli.core.cli import UsageTaggedGroup, new_typer
from devops_cli.core.dependency_audit import (
    AuditVerdict,
    audit_verdict,
)
from devops_cli.core.process import prepare_tool_cmd, run_subprocess
from devops_cli.dry_run import dry_run_class, is_dry_run, render_dry_run_result, set_dry_run
from devops_cli.dry_run.requests import PlannedRequest, render_request_plan
from devops_cli.lang import HELP, MESSAGES
from devops_cli.output import (
    escape_text,
    print_error,
    print_info,
    print_muted,
    print_section,
    print_success,
    print_table,
    print_warning,
    write_stderr,
    write_stdout,
)
from devops_cli.telemetry import trace_span
from devops_cli.telemetry.instruments import CI_CHECKS_TOTAL, CI_GATE_SLOT_WAIT, emit

if TYPE_CHECKING:
    from devops_cli.ci.job_time import Alarm, JobTimeCheck, JobTimeReport
    from devops_cli.ci.mutate import MutationTarget
    from devops_cli.core.test_selection import SuiteImports


def _asks_for_help(ctx: Any, args: list[str]) -> bool:
    """Whether a subcommand's arguments ask for its help, which Click prints without running it.

    Arguments after `--` are positional, so a path spelled like a help option does not count.
    """
    options = args[: args.index("--")] if "--" in args else args
    return not set(options).isdisjoint(ctx.help_option_names)


class FileOrSubcommandGroup(UsageTaggedGroup):
    """The group of `devops ci`, which also records whether a subcommand asks for help."""

    def invoke(self, ctx: Any) -> Any:
        if ctx._protected_args:
            ctx.meta[CONST_CI_SUBCOMMAND_SHOWS_HELP_META_KEY] = _asks_for_help(ctx, ctx.args)
        return super().invoke(ctx)


app = new_typer(cls=FileOrSubcommandGroup, help=HELP.ci.app)

# The severity the security row scans `src/` at: every Bandit finding in the product needs a fix or
# a reviewed nosec marker that names its rules and a reason (#1538). `tests/` keeps
# DEFAULT_BANDIT_SEVERITY.
_BANDIT_SOURCE_SEVERITY: Final[str] = "low"
# syrupy fails a pytest session that leaves a snapshot of a collected module unused. A shard runs a
# part of the suite and a collection runs no test, so both give this option, which makes that
# failure a warning (#5606).
_SNAPSHOT_WARN_UNUSED: Final[str] = "--snapshot-warn-unused"
# A repeat run on workers replaces addopts' `--dist worksteal`, which splits the tests of one file
# across workers, with `loadfile`, which runs all tests of one file on one worker in their
# shuffled order. A test that leaves state behind then meets the tests of its own file, as on one
# process (#6564).
_REPEAT_SCHEDULING: Final[tuple[str, ...]] = ("--dist", "loadfile")

# The names of every row in the check registry, in registry order (#5451).
CHECK_ROW_NAMES: Final[tuple[str, ...]] = CONST_CI_CHECK_ROW_NAMES

# The help of a row whose command does more than run one check, in place of the generated text
# (#4779). A local run of the hygiene hooks fixes the files that a hook changes, and the generated
# text hides that.
_ROW_HELP: Final[dict[str, str]] = {
    "hooks": (
        "Run the pre-commit hygiene hooks over every file. "
        "A local run fixes the files that a hook changes."
    ),
}


def _row_help(name: str) -> str:
    """The help of the row `name`: its own text, or the generated one."""
    return _ROW_HELP.get(name, f"Run the {name} check.")


def _get_project_root() -> Path:
    """The worktree the CI checks verify: the nearest enclosing git work tree, else stop (#7369).

    It is resolved on every call, from the current directory, so a long-lived process that
    imported this module elsewhere (the in-process MCP server) still checks the right tree.
    """
    from devops_cli.core.repo import find_gate_root
    from devops_cli.exceptions.git import GitOperationError

    try:
        return find_gate_root()
    except GitOperationError as exc:
        if is_dry_run():
            return Path.cwd().resolve()
        print_error(exc.message, prefix=False, safe=True)
        raise typer.Exit(1) from exc


def _announce_gate_root(root: Path) -> None:
    """Name the tree the gate checks, with a warning for each thing that slows or breaks it."""
    from devops_cli.ci.diagnostics import gate_root_warnings

    print_info(MESSAGES.ci.gate_root.format(root=root), safe=True)
    for warning in gate_root_warnings(root):
        print_warning(warning, safe=True)


class CheckResult(BaseModel):
    """Immutable result record for a single CI pipeline check."""

    model_config = ConfigDict(frozen=True)

    name: str
    display_title: str
    passed: bool
    duration_seconds: float
    stdout: str = ""
    stderr: str = ""
    timed_out: bool = False
    timeout_seconds: float | None = None
    dry_run: bool = False
    requests: tuple[PlannedRequest, ...] = ()
    # Why the host could not run the check, which then started nothing and did not fail.
    skipped: str | None = None


class CheckSpec(BaseModel):
    """Specification defining an individual CI quality gate check."""

    model_config = ConfigDict(frozen=True)

    name: str
    display_title: str
    cmd: list[str]
    span_name: str
    metric_step: str
    fix_cmd: list[str] | None = None
    # Commands the check runs after `cmd`, each as a process of its own and without a shell. The
    # check passes only when `cmd` and every one of these exit 0.
    also_cmds: list[list[str]] = Field(default_factory=list)
    # Whether the commands are dependency audits, whose failure is read by the kind of command
    # (`devops_cli.core.dependency_audit`) and reported as a finding or an audit that did not run.
    dependency_audit: bool = False
    # The bound of the check, or None for `DEFAULT_SUBPROCESS_TIMEOUT_SECONDS`. A row inside a
    # shorter job bound sets its own, so its timeout fires before the job limit (#4683).
    timeout_seconds: float | None = None
    # Whether the check keeps the host's CPUs busy for minutes: a p90 above 200 s in the CI cache
    # of the host (#2336). A run that selects one waits for a gate slot (`_gate_slot`).
    heavy: bool = False
    # The check of the host that the row needs: it returns why the host cannot run the row, or
    # None when it can. A row whose host cannot run it starts no command and shows as skipped.
    host_refusal: Callable[[], str | None] | None = None

    @property
    def commands(self) -> list[list[str]]:
        """Every command the check runs, in order."""
        return [self.cmd, *self.also_cmds]


# =============================================================================
# Environment & Subprocess Helpers
# =============================================================================


def _verify_python_314_environment() -> bool:
    """Verify runtime environment meets strict Python 3.14+ requirements."""
    import sys

    if sys.version_info < (3, 14):  # noqa: UP036
        ver_str = sys.version.split()[0]
        print_error(
            MESSAGES.ci.python_version_fail.format(
                required=DEFAULT_PYTHON_VERSION, current=ver_str
            ),
            prefix=False,
        )
        return False
    return True


# uv's malware check asks api.osv.dev before a command starts. A short DNS failure of that host
# stops a gate row that installs no package, so each gate command runs with the check off. The
# steps that install a package keep it on (#4881).
_GATE_ROW_ENV: dict[str, str] = {"UV_MALWARE_CHECK": "0"}


def _with_uv_preview(cmd: Sequence[str]) -> list[str]:
    """`cmd`, with uv's malware-check and check-command preview features on when it starts uv."""
    return prepare_tool_cmd(cmd)


def _planned_request_for_cmd(
    cmd: Sequence[str],
    *,
    env: dict[str, str] | None = None,
    condition: str = "",
    repeat: str = "",
) -> PlannedRequest:
    """Construct a PlannedRequest for a command, inserting uv preview flags when needed."""
    full_cmd = _with_uv_preview(cmd)
    env_tuple = tuple((k, v) for k, v in sorted(env.items())) if env else ()
    return PlannedRequest(
        method="run",
        target=full_cmd[0] if full_cmd else "",
        argv=tuple(full_cmd),
        env=env_tuple,
        condition=condition,
        repeat=repeat,
    )


def _stop_signals_to_handle() -> list[signal.Signals]:
    """The stop signals a run may take over: none off the main thread, which cannot set signal
    handlers, and none this process ignores, as under `nohup`, where the ignore stands."""
    if threading.current_thread() is not threading.main_thread():
        return []
    present = [
        getattr(signal, name) for name in CONST_CI_RUN_STOP_SIGNAL_NAMES if hasattr(signal, name)
    ]
    return [sig for sig in present if signal.getsignal(sig) is not signal.SIG_IGN]


@contextlib.contextmanager
def _cancelled_by_stop_signals(
    loop: asyncio.AbstractEventLoop, cancel: Callable[[], object]
) -> Iterator[None]:
    """While it lasts, Ctrl-C's SIGINT, SIGTERM and SIGHUP call `cancel` on `loop`, and the
    previous handlers come back after; one set outside Python, which Python cannot put back, comes
    back as the default.

    `loop.add_signal_handler` writes each signal to the loop's own pipe, so the signal wakes the
    loop wherever it lands. A handler that `signal.signal` sets runs only when the main thread runs
    bytecode again: a signal that came just before the loop started to wait, or that the kernel
    handed to another thread, was handled only when the child exited (#2092). Each signal only
    cancels the run's task and raises nothing, so the stop takes a second signal at its next wait
    and still sends its SIGKILL. `asyncio.run`'s own Ctrl-C handler raised KeyboardInterrupt at a
    second Ctrl-C between any two bytecodes, also before the stop's `try` (#2069)."""
    previous: dict[signal.Signals, Any] = {}
    try:
        for sig in _stop_signals_to_handle():
            previous[sig] = signal.getsignal(sig)
            loop.add_signal_handler(sig, cancel)
        yield
    finally:
        for sig, handler in previous.items():
            loop.remove_signal_handler(sig)
            signal.signal(sig, signal.SIG_DFL if handler is None else handler)


async def _until_stopped[T](run: Awaitable[T]) -> T:
    """The result of `run`, which Ctrl-C, SIGTERM or SIGHUP cancels. A cancelled run stops each
    child that it started in a session of its own with the child's whole process group, so a
    supervisor such as coreutils `timeout` leaves no child running (#1669, #4775)."""
    task = asyncio.current_task()

    def cancel() -> None:
        if task is not None:
            task.cancel()

    with _cancelled_by_stop_signals(asyncio.get_running_loop(), cancel):
        return await run


async def _run_in_own_session(
    cmd: list[str], root: Path, timeout: float, capture_output: bool, env: dict[str, str] | None
) -> subprocess.CompletedProcess[str]:
    """Run `cmd` in a session of its own, which a timeout, Ctrl-C, SIGTERM or SIGHUP stops as a
    whole process group."""
    from devops_cli.core.process import run_subprocess_async

    return await _until_stopped(
        run_subprocess_async(cmd, cwd=root, timeout=timeout, capture_output=capture_output, env=env)
    )


def _session_returncode(
    cmd: list[str], root: Path, timeout: float, capture_output: bool, env: dict[str, str] | None
) -> int:
    """The exit code of `cmd` run in a session of its own (#1669). A timeout of `subprocess.run`
    kills only `uv`, which left pytest running; stopping the session's whole group stops pytest
    and its workers with it. A run past `timeout` fails, naming the command and timeout; one
    stopped by Ctrl-C, SIGTERM or SIGHUP exits as cancelled."""
    try:
        result = asyncio.run(_run_in_own_session(cmd, root, timeout, capture_output, env))
    except subprocess.TimeoutExpired:
        timed_out = MESSAGES.ci.run_timed_out.format(
            command=shlex.join(cmd), timeout=f"{timeout:g}s"
        )
        print_error(timed_out, prefix=False, safe=True)
        return CONST_EXIT_FAILURE
    except asyncio.CancelledError:
        raise typer.Exit(CONST_EXIT_CANCELLED) from None
    return int(result.returncode)


def _returncode(
    cmd: list[str],
    timeout: float = DEFAULT_SUBPROCESS_TIMEOUT_SECONDS,
    capture_output: bool = False,
    env: dict[str, str] | None = None,
    *,
    own_session: bool = False,
) -> int:
    """Run a CI check subprocess synchronously and return its exit code; 0 in a dry run. With
    `own_session`, the command runs in a session of its own and is stopped as a whole process
    group. The command installs no package, so it runs with uv's malware check off (#4881)."""
    env = {**_GATE_ROW_ENV, **(env or {})}
    if is_dry_run():
        req = _planned_request_for_cmd(cmd, env=env)
        render_request_plan(MESSAGES.ci.ci_dry_run_heading, [req])
        return 0
    root = _get_project_root()
    full_cmd = _with_uv_preview(cmd)
    if own_session:
        return _session_returncode(full_cmd, root, timeout, capture_output, env)
    result = run_subprocess(
        full_cmd, cwd=root, timeout=timeout, capture_output=capture_output, env=env
    )
    return int(result.returncode)


def _run(
    cmd: list[str],
    timeout: float = DEFAULT_SUBPROCESS_TIMEOUT_SECONDS,
    capture_output: bool = False,
    env: dict[str, str] | None = None,
    *,
    own_session: bool = False,
) -> bool:
    """Run a CI check subprocess synchronously; whether it passed."""
    code = _returncode(
        cmd, timeout=timeout, capture_output=capture_output, env=env, own_session=own_session
    )
    return code == 0


def _audit_reading(
    cmd: Sequence[str], run: subprocess.CompletedProcess[str]
) -> tuple[str | None, list[str]]:
    """What a run of an audit command says went wrong, read by the kind of command (None when the
    audit was clean), and a line for each ignore entry it used and each that expired."""
    stdout = run.stdout or ""
    verdict = audit_verdict(cmd, run.returncode, stdout)
    if verdict is AuditVerdict.CLEAN:
        return None, []
    template = (
        MESSAGES.ci.audit_vulnerable
        if verdict is AuditVerdict.VULNERABLE
        else MESSAGES.ci.audit_not_run
    )
    return template.format(code=run.returncode, tool=cmd[0]), []


def _report_audit(cmd: list[str]) -> bool:
    """Run one audit command with its output captured, which its verdict reads. When it was not
    clean, show the output and say why; whether it was clean."""
    run: subprocess.CompletedProcess[str] = run_subprocess(
        _with_uv_preview(cmd),
        cwd=_get_project_root(),
        timeout=DEFAULT_SUBPROCESS_TIMEOUT_SECONDS,
        capture_output=True,
        env=_GATE_ROW_ENV,
    )
    failure, notes = _audit_reading(cmd, run)
    if failure is not None:
        _write_process_output(run.stdout, run.stderr)
    for note in notes:
        print_info(note, safe=True)
    if failure is not None:
        print_error(failure, prefix=False)
    return failure is None


def _run_audits() -> bool:
    """Run every command of the `audit` check, as one plan in a dry run; whether all were clean.
    A command that fails does not stop the ones after it, so one run reports every failure."""
    commands = get_check_spec("audit").commands
    if is_dry_run():
        render_request_plan(
            MESSAGES.ci.ci_dry_run_heading,
            [_planned_request_for_cmd(cmd, env=_GATE_ROW_ENV) for cmd in commands],
        )
        return True
    return all([_report_audit(cmd) for cmd in commands])


def _section(title: str) -> None:
    print_section(f" {title} ", style="cyan")


def _is_active_coverage_worker(path: Path) -> bool:
    """Check if a .coverage worker file belongs to an active running process."""
    match = re.search(r"[._]pid(\d+)[._]", path.name)
    if not match:
        return False
    try:
        os.kill(int(match.group(1)), 0)
        return True
    except OSError:
        return False


def _is_recent_coverage_file(path: Path, threshold_seconds: float = 60.0) -> bool:
    """Check if a coverage file was written recently and may be in active use."""
    try:
        return (time.time() - path.stat().st_mtime) < threshold_seconds
    except OSError:
        return False


def _unlink_coverage_path(path: Path) -> None:
    """Unlink a coverage file if not protected by active process ownership."""
    if _is_active_coverage_worker(path) or _is_recent_coverage_file(path):
        return
    try:
        path.unlink(missing_ok=True)
    except OSError:
        pass


def _clean_coverage_artifacts() -> None:
    """Clean up residual `.coverage.*` worker files from the checked tree and .data/.

    The combined `.data/.coverage` stays: `devops ci coverage --build-index` and CI's
    `coverage xml` read it after the gate (#1743).
    """
    if is_dry_run():
        return
    current_root = _get_project_root()
    for target_dir in (current_root, current_root / ".data"):
        if target_dir.exists():
            for path in target_dir.glob(".coverage.*"):
                _unlink_coverage_path(path)


def _format_process_output(raw: str | bytes | None) -> str:
    """Safely decode raw subprocess output to string."""
    if not raw:
        return ""
    if isinstance(raw, str):
        return raw
    return raw.decode("utf-8", errors="replace")


def _write_process_output(stdout: str | bytes | None, stderr: str | bytes | None) -> None:
    """Write what a process printed, each stream to its own, when it printed anything."""
    if out := _format_process_output(stdout):
        write_stdout(out.rstrip() + "\n")
    if err := _format_process_output(stderr):
        write_stderr(err.rstrip() + "\n")


def _format_check_badge(passed: bool) -> str:
    """Format rich terminal badge for check status."""
    return "[green]✓ pass[/green]" if passed else "[bold red]✗ fail[/bold red]"


def _check_row_line(badge: str, name: str, text: str) -> str:
    """A row line with its literal row name, which `--only` and `--skip` take (#5033).

    `print_muted` reads the line as Rich markup, so the name is escaped with its brackets:
    `[format]` would otherwise read as a style tag and disappear."""
    label = escape_text(f"[{name}]")
    return f"  {badge} {label} {text}"


def _planned_requests(spec: CheckSpec) -> tuple[PlannedRequest, ...]:
    """The request each command of the check would make, with uv's malware check off (#4881)."""
    return tuple(_planned_request_for_cmd(cmd, env=_GATE_ROW_ENV) for cmd in spec.commands)


def _merged_run(
    earlier: subprocess.CompletedProcess[str], later: subprocess.CompletedProcess[str]
) -> subprocess.CompletedProcess[str]:
    """One run for two: the first non-zero exit code, else 0, and the output of both in order."""
    return subprocess.CompletedProcess(
        earlier.args,
        earlier.returncode or later.returncode,
        (earlier.stdout or "") + (later.stdout or ""),
        (earlier.stderr or "") + (later.stderr or ""),
    )


def _with_audit_failure_line(
    cmd: Sequence[str], run: subprocess.CompletedProcess[str]
) -> subprocess.CompletedProcess[str]:
    """`run` of an audit command, with the ignore entries it used or that expired and what it says
    went wrong at the end of its error output. A run whose every finding an entry ignores passes."""
    failure, notes = _audit_reading(cmd, run)
    lines = [*notes, *([failure] if failure is not None else [])]
    code = run.returncode if failure is not None else 0
    if not lines and code == run.returncode:
        return run
    text = "".join(f"{line}\n" for line in lines)
    return subprocess.CompletedProcess(run.args, code, run.stdout, (run.stderr or "") + text)


async def _run_check_commands(
    spec: CheckSpec, root: Path, timeout: float, capture_output: bool
) -> subprocess.CompletedProcess[str]:
    """Run each command of the check in turn, even after one fails, and answer as a single run.
    A dependency audit is run with its output captured, which its verdict reads, and a failed one
    says what went wrong, as `devops ci audit` does."""
    from devops_cli.core.process import run_subprocess_async

    runs = [
        await run_subprocess_async(
            _with_uv_preview(cmd),
            cwd=root,
            timeout=timeout,
            capture_output=capture_output or spec.dependency_audit,
            env=_GATE_ROW_ENV,
        )
        for cmd in spec.commands
    ]
    if spec.dependency_audit:
        runs = [
            _with_audit_failure_line(cmd, run) for cmd, run in zip(spec.commands, runs, strict=True)
        ]
    first, *rest = runs
    return functools.reduce(_merged_run, rest, first)


def _count_check(step: str, *, passed: bool) -> None:
    """Count one check that the gate ran, by its step and outcome."""
    emit(CI_CHECKS_TOTAL, 1.0, {"step": step, "outcome": "pass" if passed else "fail"})


async def _execute_check_async(
    spec: CheckSpec | str,
    display_title: str | None = None,
    cmd: list[str] | None = None,
    span_name: str | None = None,
    metric_step: str | None = None,
    timeout: float = DEFAULT_SUBPROCESS_TIMEOUT_SECONDS,
    capture_output: bool = True,
    apply_fix: bool = False,
) -> CheckResult:
    """Execute an individual CI verification step asynchronously and record telemetry."""
    bound = spec.timeout_seconds if isinstance(spec, CheckSpec) else None
    if bound is not None:
        timeout = bound
    if isinstance(spec, str):
        check_spec = CheckSpec(
            name=spec,
            display_title=display_title or spec,
            cmd=cmd or [],
            span_name=span_name or f"ci.step.{spec}",
            metric_step=metric_step or spec,
        )
    else:
        check_spec = spec

    if is_dry_run():
        return CheckResult(
            name=check_spec.name,
            display_title=check_spec.display_title,
            passed=False,
            dry_run=True,
            duration_seconds=0.0,
            stdout="",
            stderr="",
            requests=_planned_requests(check_spec),
        )

    start_time = clock.monotonic()
    root = _get_project_root()

    with trace_span(check_spec.span_name):
        try:
            if check_spec.host_refusal is not None:
                refusal = await asyncio.to_thread(check_spec.host_refusal)
                if refusal is not None:
                    print_muted(
                        _check_row_line(
                            "–", check_spec.name, MESSAGES.ci.row_skipped.format(cause=refusal)
                        ),
                        safe=True,
                    )
                    return CheckResult(
                        name=check_spec.name,
                        display_title=check_spec.display_title,
                        passed=True,
                        duration_seconds=0.0,
                        skipped=refusal,
                    )

            proc = await _run_check_commands(check_spec, root, timeout, capture_output)
            passed = proc.returncode == 0
            dur = clock.monotonic() - start_time
            _count_check(check_spec.metric_step, passed=passed)
            from devops_cli.output import format_duration

            badge = _format_check_badge(passed)
            print_muted(
                _check_row_line(
                    badge,
                    check_spec.name,
                    f"{check_spec.display_title} ({format_duration(dur)})",
                )
            )
            sys.stdout.flush()
            return CheckResult(
                name=check_spec.name,
                display_title=check_spec.display_title,
                passed=passed,
                duration_seconds=dur,
                stdout=_format_process_output(getattr(proc, "stdout", "")),
                stderr=_format_process_output(getattr(proc, "stderr", "")),
            )
        except subprocess.TimeoutExpired as exc:
            dur = clock.monotonic() - start_time
            _count_check(check_spec.metric_step, passed=False)
            badge = _format_check_badge(False)
            timeout_val = exc.timeout or timeout
            timeout_str = f"{timeout_val:g}s"
            print_muted(
                _check_row_line(
                    badge,
                    check_spec.name,
                    f"{check_spec.display_title} (timed out after {timeout_str})",
                )
            )
            sys.stdout.flush()
            return CheckResult(
                name=check_spec.name,
                display_title=check_spec.display_title,
                passed=False,
                duration_seconds=dur,
                stdout="",
                stderr=f"Check '{check_spec.name}' timed out after {timeout_str}.",
                timed_out=True,
                timeout_seconds=float(timeout_val),
            )
        except asyncio.CancelledError:
            # A stop signal cancelled the gate, and the row's process group is stopped. The line
            # names the row, because the supervisor that sent the signal names none (#4775).
            from devops_cli.output import format_duration

            stopped_after = format_duration(clock.monotonic() - start_time)
            print_muted(
                _check_row_line(
                    _format_check_badge(False),
                    check_spec.name,
                    f"{check_spec.display_title} (stopped after {stopped_after})",
                )
            )
            sys.stdout.flush()
            raise


# =============================================================================
# Gate Slots
# =============================================================================


@contextlib.contextmanager
def _gate_slot(needed: bool) -> Iterator[None]:
    """Hold one of the host's gate slots for the body when it runs CPU-heavy work (#2336).

    The gates of several agents share one host, and a full-suite pytest starts a worker for each
    CPU, so gates that run at once make each other several times slower. A run that needs a
    slot waits for one and says who holds them. A run that needs none, and a dry run, hold none.
    The wait is recorded and comes before the caller's clock starts.
    """
    if not needed or is_dry_run():
        yield
        return
    from devops_cli.ci.gate_slots import gate_slot, gate_slot_count, gate_slots_directory
    from devops_cli.config.settings import load_settings

    root = _get_project_root()
    slots = gate_slot_count(load_settings().ci.gate_slots)
    with gate_slot(
        gate_slots_directory(root),
        slots,
        holder=f"{os.getpid()} {root}",
        notify=lambda message: print_info(message, safe=True),
    ) as waited:
        emit(CI_GATE_SLOT_WAIT, waited)
        yield


# =============================================================================
# Pipeline Execution
# =============================================================================


def _resolve_pytest_cmd(*, shard: int = 1, shards: int = 1) -> list[str]:
    """Construct check command line arguments for the pytest and coverage row.

    The row prints the term report and writes no XML report: only CI's changed-line coverage
    step reads `coverage.xml`, and it writes the file from the combined data (#1743).

    With `shards` above 1 the row runs the part `shard` of the suite (#3050). It passes the paths
    of the test files of that part to pytest, so pytest collects no file of another shard: a plugin
    that deselects after collection makes every xdist worker collect the whole suite (#2371). A
    shard measures a part of the tree: it checks no floor and prints no report, and the job that
    combines the data of every shard does both. A shard also warns on, and does not fail on, an
    unused snapshot: the snapshots of the tests in the other shards are unused in it. A shard writes
    the time of each test to a JUnit XML report, which CI uploads with the coverage data, and its
    log gives the reason of each skip (#4673).
    """
    from devops_cli.core.test_selection import shard_test_files

    cmd = [
        "uv",
        "run",
        "pytest",
        f"--durations={CONST_CI_SLOWEST_TESTS_SHOWN}",
        "--cov=src",
    ]
    if shards == 1:
        return [*cmd, "--cov-report=term-missing"]
    return [
        *cmd,
        "--cov-report=",
        "--cov-fail-under=0",
        _SNAPSHOT_WARN_UNUSED,
        f"-r{CONST_CI_SHARD_SUMMARY_CHARS}",
        f"--junitxml={CONST_CI_SHARD_JUNIT_PATH}",
        *shard_test_files(shard, shards, _get_project_root()),
    ]


def _with_test_shard(specs: Sequence[CheckSpec], *, shard: int, shards: int) -> list[CheckSpec]:
    """The rows `specs`, with the command of the `test` row set to run its part of the suite."""
    return [
        spec.model_copy(
            update={
                "cmd": _resolve_pytest_cmd(shard=shard, shards=shards),
                "timeout_seconds": DEFAULT_CI_TEST_SHARD_TIMEOUT_SECONDS,
            }
        )
        if spec.name == "test"
        else spec
        for spec in specs
    ]


def _bandit_cmd(target: str, severity: str) -> list[str]:
    """Bandit over `target`, walking its directories, with the repository's `.bandit` and
    reporting `severity` and above, under `nice`: in the full gate it runs beside the test row's
    workers, the gate's critical path, and takes the CPU they leave idle (#1725). A target on the
    command line replaces the targets of `.bandit`, which still applies its skips."""
    return [
        "uv",
        "run",
        "nice",
        "-n",
        str(DEFAULT_CI_BANDIT_NICENESS),
        "bandit",
        "-r",
        target,
        "--ini",
        CONST_BANDIT_INI_NAME,
        "--severity-level",
        severity.lower(),
    ]


def _bandit_cmds(tests_severity: str) -> list[list[str]]:
    """The security row's Bandit runs: `src` at low severity and above, so a new low finding in
    the product fails the gate, then `tests` at `tests_severity` (#1538). Each file is scanned once,
    as one run over both targets scanned it."""
    return [
        _bandit_cmd(CONST_SOURCE_ROOT_DIR, _BANDIT_SOURCE_SEVERITY),
        _bandit_cmd(CONST_TESTS_ROOT_DIR, tests_severity),
    ]


def _osv_audit_cmds() -> list[list[str]]:
    """`osv-scanner` of the `package-lock.json` at the root, which pins OpenSpec and Style
    Dictionary (#6409, #6419), as the repository holds it, which needs no install. The devtools image
    audits the locks of the tools that it installs (#4363)."""
    return [build_osv_audit_cmd("package-lock.json")]


# The git row records every scenario of the git fake again with the real git, outside pytest, and
# fails when a committed transcript differs (#2146). `git` is on the stock runner.
_GIT_TRANSCRIPTS_SCRIPT = (
    "import sys; from tests.support.git_recording import main; sys.exit(main(['--check']))"
)

# The test-settings row checks pyproject.toml timeout settings and tests/conftest.py environment (#2173).
_TEST_SETTINGS_SCRIPT = (
    "import sys; from tests.support.check_test_settings import main; sys.exit(main())"
)


# The contract suites that run the real sandbox: the cases with the `bwrap` mark, which a default
# test run deselects (#2149, #4715).
_BWRAP_SUITE_FILES: Final[tuple[str, ...]] = (
    "tests/sandbox/test_host_sandbox.py",
    "tests/ai/test_tool_executor_contract.py",
)
# The bound of each bwrap test, in seconds. `Static Analysis` runs the row on a GitHub-hosted
# runner, and its gate step has a longer limit (`timeout-minutes` in `ci.yml`), so a hung test
# fails with its own report before the step stops the job. The slowest test takes 2 s locally.
_BWRAP_TEST_TIMEOUT_SECONDS: Final[int] = 60


def _sandbox_host_refusal() -> str | None:
    """Why this host cannot make a bubblewrap sandbox: bubblewrap and prlimit are installed and a
    fixed probe (`bwrap --unshare-all --ro-bind / / -- true`) exits 0. Raises
    `subprocess.TimeoutExpired` when the probe times out (#5119)."""
    bwrap = shutil.which("bwrap")
    if bwrap is None:
        return "bubblewrap (bwrap) is not installed"
    if shutil.which(CONST_TOOL_PRLIMIT_BINARY) is None:
        return f"{CONST_TOOL_PRLIMIT_BINARY} (util-linux) is not installed"

    done = run_subprocess(
        [bwrap, "--unshare-all", "--ro-bind", "/", "/", "--", "true"],
        quiet=True,
        check=False,
        input="",
        timeout=CONST_TOOL_SANDBOX_CHECK_TIMEOUT_SECONDS,
    )
    if done.returncode == 0:
        return None
    detail = next(iter(done.stderr.strip().splitlines()), f"exit code {done.returncode}")
    return f"bubblewrap cannot make a sandbox on this host: {detail}"


def _domain_host_refusal() -> str | None:
    """Why the `domain` row has nothing to read: the config sets neither `k8s.domain` nor
    `cloudflare.domain` (#5295). None when it sets one."""
    from devops_cli.config.settings import load_settings
    from devops_cli.core.dns_names import configured_domains

    return None if configured_domains(load_settings()) else MESSAGES.ci.domain_not_configured


def _python_check_cmd(module: str) -> list[str]:
    """The command that runs the `main` of a module of `tests/gate`: a check of committed files and
    tool configuration, which is a row of `devops ci` and no pytest test (#2164)."""
    return ["uv", "run", "python", "-c", CONST_GATE_ROW_SCRIPT.format(module=module)]


def get_check_specs() -> list[CheckSpec]:
    """Return the single ordered table of CI quality gate check specifications."""
    from devops_cli.ci.typecheck import TYPECHECK_PATHS, typecheck_argv

    return [
        CheckSpec(
            name="test",
            display_title=MESSAGES.ci.pytest_coverage,
            cmd=_resolve_pytest_cmd(),
            span_name="ci.step.test_and_coverage",
            metric_step="test",
            heavy=True,
        ),
        CheckSpec(
            name="lint",
            display_title=MESSAGES.ci.ruff_check,
            cmd=["uv", "run", "ruff", "check", "--config", CONST_PYPROJECT_FILENAME, "."],
            also_cmds=[_python_check_cmd("ruff_config")],
            span_name="ci.step.lint",
            metric_step="lint",
            fix_cmd=[
                "uv",
                "run",
                "ruff",
                "check",
                "--config",
                CONST_PYPROJECT_FILENAME,
                "--fix",
                ".",
            ],
        ),
        CheckSpec(
            name="format",
            display_title=MESSAGES.ci.ruff_format,
            cmd=["uv", "run", "ruff", "format", "--check", "."],
            span_name="ci.step.format",
            metric_step="format",
            fix_cmd=["uv", "run", "ruff", "format", "."],
        ),
        CheckSpec(
            name="typecheck",
            display_title=f"mypy (py{DEFAULT_PYTHON_VERSION.replace('.', '')} strict)",
            cmd=typecheck_argv(TYPECHECK_PATHS),
            span_name="ci.step.typecheck",
            metric_step="typecheck",
            heavy=True,
        ),
        CheckSpec(
            name="audit",
            display_title=MESSAGES.ci.dependency_audit,
            cmd=["uv", "audit"],
            also_cmds=_osv_audit_cmds(),
            dependency_audit=True,
            span_name="ci.step.audit",
            metric_step="audit",
        ),
        CheckSpec(
            name="security",
            display_title=MESSAGES.ci.bandit_scan,
            cmd=_bandit_cmds(DEFAULT_BANDIT_SEVERITY)[0],
            also_cmds=_bandit_cmds(DEFAULT_BANDIT_SEVERITY)[1:],
            span_name="ci.step.security",
            metric_step="security",
            heavy=True,
        ),
        CheckSpec(
            name="actionlint",
            display_title=MESSAGES.ci.actionlint,
            cmd=["actionlint"],
            span_name="ci.step.actionlint",
            metric_step="actionlint",
        ),
        CheckSpec(
            name="zizmor",
            display_title=MESSAGES.ci.zizmor,
            cmd=["uv", "run", "devops", "scan", "workflows"],
            span_name="ci.step.zizmor",
            metric_step="zizmor",
        ),
        CheckSpec(
            name="docs",
            display_title=MESSAGES.ci.docs_validation,
            cmd=["uv", "run", "devops", "docs", "check"],
            also_cmds=[_python_check_cmd("rumdl_links")],
            span_name="ci.step.docs",
            metric_step="docs",
            fix_cmd=["uv", "run", "devops", "docs", "generate"],
        ),
        CheckSpec(
            name="uv-check",
            display_title=MESSAGES.ci.uv_check,
            cmd=["uv", "check"],
            span_name="ci.step.uv-check",
            metric_step="uv-check",
        ),
        CheckSpec(
            name="lockfile",
            display_title=MESSAGES.ci.uv_lock,
            cmd=["uv", "lock", "--check"],
            span_name="ci.step.lockfile",
            metric_step="lockfile",
        ),
        CheckSpec(
            name="build",
            display_title=MESSAGES.ci.uv_build,
            cmd=["uv", "build", "--quiet"],
            span_name="ci.step.build",
            metric_step="build",
        ),
        CheckSpec(
            name="outdated",
            display_title=MESSAGES.ci.uv_outdated,
            cmd=["uv", "tree", "--outdated", "--depth=1"],
            span_name="ci.step.outdated",
            metric_step="outdated",
        ),
        CheckSpec(
            name="deps",
            display_title=MESSAGES.ci.deps,
            cmd=["uv", "run", "deptry", "src"],
            span_name="ci.step.deps",
            metric_step="deps",
        ),
        CheckSpec(
            name="constructs",
            display_title=MESSAGES.ci.constructs,
            cmd=["uv", "run", "ast-grep", *CONST_AST_GREP_SCAN_ARGS],
            also_cmds=[
                ["uv", "run", "ast-grep", "test", "--skip-snapshot-tests"],
                _python_check_cmd("construct_gate"),
            ],
            span_name="ci.step.constructs",
            metric_step="constructs",
        ),
        CheckSpec(
            name="devcontainer",
            display_title=MESSAGES.ci.devcontainer_validation,
            cmd=["uv", "run", "devops", "devcontainer", "validate", "--workspace", "."],
            span_name="ci.step.devcontainer",
            metric_step="devcontainer",
        ),
        CheckSpec(
            name="hadolint",
            display_title=MESSAGES.ci.hadolint,
            cmd=["uv", "run", "pre-commit", "run", "hadolint", "--all-files"],
            span_name="ci.step.hadolint",
            metric_step="hadolint",
        ),
        CheckSpec(
            name="hooks",
            display_title="pre-commit hygiene hooks",
            cmd=[
                "uv",
                "run",
                "pre-commit",
                "run",
                "--all-files",
                "--hook-stage",
                "manual",
                "--show-diff-on-failure",
            ],
            span_name="ci.step.hooks",
            metric_step="hooks",
        ),
        CheckSpec(
            name="openspec",
            display_title=MESSAGES.ci.openspec_validation,
            cmd=["uv", "run", "devops", "openspec", "check"],
            span_name="ci.step.openspec",
            metric_step="openspec",
        ),
        CheckSpec(
            name="git",
            display_title=MESSAGES.ci.git_transcripts,
            cmd=["uv", "run", "python", "-c", _GIT_TRANSCRIPTS_SCRIPT],
            span_name="ci.step.git",
            metric_step="git",
        ),
        CheckSpec(
            name="test-settings",
            display_title=MESSAGES.ci.test_settings,
            cmd=["uv", "run", "python", "-c", _TEST_SETTINGS_SCRIPT],
            span_name="ci.step.test_settings",
            metric_step="test_settings",
        ),
        CheckSpec(
            name="bwrap",
            display_title=MESSAGES.ci.bwrap_contract,
            cmd=[
                "uv",
                "run",
                "pytest",
                "-m",
                "bwrap",
                "-n",
                "0",
                f"--timeout={_BWRAP_TEST_TIMEOUT_SECONDS}",
                *_BWRAP_SUITE_FILES,
            ],
            span_name="ci.step.bwrap",
            metric_step="bwrap",
            host_refusal=_sandbox_host_refusal,
        ),
        # kube-linter builds the product base k8s/devops and lints it with the checks of
        # `.kube-linter.yaml` (#6068). This repository holds no environment tree (#7290).
        CheckSpec(
            name="kube-linter",
            display_title=MESSAGES.ci.kube_linter,
            cmd=["uv", "run", "devops", "k8s", "lint", "k8s/devops"],
            span_name="ci.step.kube_linter",
            metric_step="kube_linter",
        ),
        # The `k8s` row needs `kubectl` and the files of the checkout and, for a folder that builds
        # a base of another repository, such as `k8s/devops/valkey-roadmap` (#7294), git and
        # github.com.
        CheckSpec(
            name="k8s",
            display_title=MESSAGES.ci.k8s_manifests,
            cmd=_python_check_cmd("k8s"),
            span_name="ci.step.k8s",
            metric_step="k8s",
        ),
        CheckSpec(
            name="test-tree",
            display_title=MESSAGES.ci.test_tree,
            cmd=_python_check_cmd("tree"),
            span_name="ci.step.test_tree",
            metric_step="test_tree",
        ),
        CheckSpec(
            name="startup-imports",
            display_title=MESSAGES.ci.startup_imports,
            cmd=_python_check_cmd("startup_imports"),
            span_name="ci.step.startup_imports",
            metric_step="startup_imports",
        ),
        CheckSpec(
            name="swallowed-failures",
            display_title=MESSAGES.ci.swallowed_failures,
            cmd=_python_check_cmd("swallowed_failures"),
            span_name="ci.step.swallowed_failures",
            metric_step="swallowed_failures",
        ),
        CheckSpec(
            name="domain",
            display_title=MESSAGES.ci.configured_domain,
            cmd=_python_check_cmd("configured_domain"),
            span_name="ci.step.domain",
            metric_step="domain",
            host_refusal=_domain_host_refusal,
        ),
        CheckSpec(
            name="roadmap-eval-commits",
            display_title=MESSAGES.ci.roadmap_eval_commits,
            cmd=_python_check_cmd("roadmap_eval_commits"),
            span_name="ci.step.roadmap_eval_commits",
            metric_step="roadmap_eval_commits",
        ),
    ]


def get_check_spec(name: str) -> CheckSpec:
    """Retrieve a single check specification by its canonical row name."""
    for spec in get_check_specs():
        if spec.name == name:
            return spec
    raise KeyError(f"Unknown check spec: {name}")


def _parse_check_names(values: Sequence[str] | None) -> list[str]:
    """Parse comma-separated or repeated check name arguments into a list of names."""
    if not values:
        return []
    names: list[str] = []
    for item in values:
        for part in item.split(","):
            cleaned = part.strip()
            if cleaned:
                names.append(cleaned)
    return names


def resolve_selected_specs(
    only: Sequence[str] | None = None,
    skip: Sequence[str] | None = None,
) -> list[CheckSpec]:
    """Filter check specifications using --only or --skip selection."""
    all_specs = get_check_specs()
    valid_names = [s.name for s in all_specs]

    only_names = _parse_check_names(only)
    skip_names = _parse_check_names(skip)

    if only_names and skip_names:
        valid_list = ", ".join(valid_names)
        write_stderr(f"Cannot combine --only and --skip options. Valid check names: {valid_list}\n")
        raise typer.Exit(2)

    if only_names:
        invalid = [n for n in only_names if n not in valid_names]
        if invalid:
            valid_list = ", ".join(valid_names)
            invalid_list = ", ".join(repr(n) for n in invalid)
            write_stderr(
                f"Invalid check name(s): {invalid_list}. Valid check names: {valid_list}\n"
            )
            raise typer.Exit(2)
        return [s for s in all_specs if s.name in only_names]

    if skip_names:
        invalid = [n for n in skip_names if n not in valid_names]
        if invalid:
            valid_list = ", ".join(valid_names)
            invalid_list = ", ".join(repr(n) for n in invalid)
            write_stderr(
                f"Invalid check name(s): {invalid_list}. Valid check names: {valid_list}\n"
            )
            raise typer.Exit(2)
        return [s for s in all_specs if s.name not in skip_names]

    return all_specs


def _find_args_after_devops_ci(tokens: list[str]) -> list[str] | None:
    """Return command line arguments following 'devops ci' if present."""
    for i in range(len(tokens) - 1):
        if tokens[i] == "devops" and tokens[i + 1] == "ci":
            return tokens[i + 2 :]
    return None


def _resolve_subcommand_row(subcmd: str, spec_names: set[str]) -> list[str]:
    """Map a single subcommand to its corresponding check row name."""
    if subcmd == "coverage":
        return ["test"]
    if subcmd in spec_names:
        return [subcmd]
    return []


def _parse_flag_values(tokens: list[str], flag: str) -> list[str]:
    """Extract argument values for --<flag>=val or --<flag> val from tokens."""
    prefix = f"--{flag}="
    flag_arg = f"--{flag}"
    vals: list[str] = []
    for i, tok in enumerate(tokens):
        if tok.startswith(prefix):
            vals.append(tok[len(prefix) :])
        elif tok == flag_arg and i + 1 < len(tokens):
            vals.append(tokens[i + 1])
    return vals


def resolve_step_rows(command_line: str) -> list[str]:
    """Resolve check table row names reached by a given workflow or CLI command line."""
    tokens = shlex.split(command_line.strip())
    rest = _find_args_after_devops_ci(tokens)
    if rest is None:
        return []

    spec_names = {s.name for s in get_check_specs()}
    if rest and not rest[0].startswith("-"):
        return _resolve_subcommand_row(rest[0], spec_names)

    only_vals = _parse_flag_values(rest, "only")
    skip_vals = _parse_flag_values(rest, "skip")
    selected = resolve_selected_specs(
        only=only_vals if only_vals else None,
        skip=skip_vals if skip_vals else None,
    )
    return [s.name for s in selected]


def _run_python_version_step() -> tuple[bool, CheckResult]:
    """Execute python runtime version verification."""
    py_t0 = time.perf_counter()
    py_ok = _verify_python_314_environment()
    py_dur = time.perf_counter() - py_t0
    _count_check("python_version", passed=py_ok)
    py_result = CheckResult(
        name="python_version",
        display_title=MESSAGES.ci.python_version_check,
        passed=py_ok,
        duration_seconds=py_dur,
    )
    from devops_cli.output import format_duration

    py_badge = "[green]✓ pass[/green]" if py_ok else "[bold red]✗ fail[/bold red]"
    print_muted(
        _check_row_line(
            py_badge,
            "python_version",
            f"{py_result.display_title} ({format_duration(py_dur)})",
        )
    )
    sys.stdout.flush()
    return py_ok, py_result


async def _run_pre_fixes_async(
    selected_specs: Sequence[CheckSpec],
    *,
    format_fix: bool,
    lint_fix: bool,
    docs_fix: bool = False,
) -> None:
    """Apply in-place modifications first before verification scans."""
    if format_fix:
        fmt_spec = next((s for s in selected_specs if s.name == "format"), None)
        if fmt_spec and fmt_spec.fix_cmd:
            await _execute_check_async(
                CheckSpec(
                    name="format_fix",
                    display_title=MESSAGES.ci.ruff_format,
                    cmd=fmt_spec.fix_cmd,
                    span_name="ci.step.format_fix",
                    metric_step="format_fix",
                )
            )
    if lint_fix:
        lint_spec = next((s for s in selected_specs if s.name == "lint"), None)
        if lint_spec and lint_spec.fix_cmd:
            await _execute_check_async(
                CheckSpec(
                    name="lint_fix",
                    display_title=MESSAGES.ci.ruff_check,
                    cmd=lint_spec.fix_cmd,
                    span_name="ci.step.lint_fix",
                    metric_step="lint_fix",
                )
            )
    if docs_fix:
        docs_spec = next((s for s in selected_specs if s.name == "docs"), None)
        if docs_spec and docs_spec.fix_cmd:
            await _execute_check_async(
                CheckSpec(
                    name="docs_fix",
                    display_title=MESSAGES.ci.docs_validation,
                    cmd=docs_spec.fix_cmd,
                    span_name="ci.step.docs_fix",
                    metric_step="docs_fix",
                )
            )


def _assemble_ci_results(
    py_result: CheckResult,
    selected_specs: Sequence[CheckSpec],
    raw_results: Sequence[CheckResult],
) -> list[CheckResult]:
    """Assemble final results including virtual coverage gate if test check was executed."""
    test_idx = next((i for i, s in enumerate(selected_specs) if s.name == "test"), None)
    if test_idx is None:
        return [py_result, *raw_results]

    test_result = raw_results[test_idx]
    coverage_result = CheckResult(
        name="coverage",
        display_title=MESSAGES.ci.pytest_coverage,
        passed=test_result.passed,
        duration_seconds=0.0,
        stdout=test_result.stdout,
        stderr=test_result.stderr,
        dry_run=test_result.dry_run,
        requests=test_result.requests,
    )
    assembled: list[CheckResult] = [py_result]
    for i, res in enumerate(raw_results):
        assembled.append(res)
        if i == test_idx:
            assembled.append(coverage_result)
    return assembled


def _collect_fix_requests(
    selected_specs: Sequence[CheckSpec],
    *,
    format_fix: bool,
    lint_fix: bool,
    docs_fix: bool,
) -> list[PlannedRequest]:
    """Collect planned requests for pre-fix steps in execution order."""
    fixes = [
        ("format", format_fix),
        ("lint", lint_fix),
        ("docs", docs_fix),
    ]
    spec_map = {s.name: s for s in selected_specs}
    requests: list[PlannedRequest] = []
    for name, enabled in fixes:
        if not enabled:
            continue
        spec = spec_map.get(name)
        if spec and spec.fix_cmd:
            requests.append(_planned_request_for_cmd(spec.fix_cmd, env=_GATE_ROW_ENV))
    return requests


def _dry_run_all_checks(
    selected_specs: Sequence[CheckSpec],
    *,
    format_fix: bool,
    lint_fix: bool,
    docs_fix: bool,
) -> list[CheckResult]:
    """Handle dry run for all checks: render request plan and return dry-run CheckResults."""
    fix_requests = _collect_fix_requests(
        selected_specs, format_fix=format_fix, lint_fix=lint_fix, docs_fix=docs_fix
    )
    check_requests = [request for s in selected_specs for request in _planned_requests(s)]
    render_request_plan(MESSAGES.ci.ci_dry_run_heading, [*fix_requests, *check_requests])
    py_result = CheckResult(
        name="python_version",
        display_title=MESSAGES.ci.python_version_check,
        passed=False,
        dry_run=True,
        duration_seconds=0.0,
    )
    raw_results = [
        CheckResult(
            name=spec.name,
            display_title=spec.display_title,
            passed=False,
            dry_run=True,
            duration_seconds=0.0,
            requests=_planned_requests(spec),
        )
        for spec in selected_specs
    ]
    return _assemble_ci_results(py_result, selected_specs, raw_results)


async def _run_all_checks_async(
    *,
    lint_fix: bool = False,
    format_fix: bool = False,
    docs_fix: bool = False,
    specs: Sequence[CheckSpec] | None = None,
) -> list[CheckResult]:
    """Execute CI verification gates concurrently using asyncio."""
    if is_dry_run():
        selected_specs = list(specs) if specs is not None else get_check_specs()
        return _dry_run_all_checks(
            selected_specs,
            format_fix=format_fix,
            lint_fix=lint_fix,
            docs_fix=docs_fix,
        )

    _clean_coverage_artifacts()

    py_ok, py_result = _run_python_version_step()
    if not py_ok:
        return [py_result]

    selected_specs = list(specs) if specs is not None else get_check_specs()
    if not selected_specs:
        return [py_result]

    await _run_pre_fixes_async(
        selected_specs,
        format_fix=format_fix,
        lint_fix=lint_fix,
        docs_fix=docs_fix,
    )

    has_test = any(s.name == "test" for s in selected_specs)
    if has_test:
        print_muted(f"  ⏳ [test] {MESSAGES.ci.pytest_coverage} running in background...")
        sys.stdout.flush()

    capture_output = len(selected_specs) != 1

    with trace_span(
        "ci.run_pipeline",
        attributes={"lint_fix": lint_fix, "format_fix": format_fix, "docs_fix": docs_fix},
    ):
        _clean_coverage_artifacts()
        tasks = [
            _execute_check_async(
                spec=spec,
                capture_output=capture_output,
            )
            for spec in selected_specs
        ]

        raw_results = await asyncio.gather(*tasks)
        _clean_coverage_artifacts()
        return _assemble_ci_results(py_result, selected_specs, raw_results)


def _print_failures(results: list[CheckResult]) -> None:
    """Print diagnostic failure outputs for failed CI checks."""
    if is_dry_run() or any(res.dry_run for res in results):
        return
    for res in results:
        if not res.passed and (res.stdout or res.stderr):
            _section(res.display_title)
            _write_process_output(res.stdout, res.stderr)


def _print_summary(
    results: list[CheckResult], total_elapsed: float, *, cached: bool = False
) -> None:
    """Render the final formatted CI Summary table."""
    if is_dry_run() or any(res.dry_run for res in results):
        return
    from devops_cli.output import format_duration

    rows: list[list[str]] = []
    for res in results:
        if res.timed_out:
            limit_str = f"{res.timeout_seconds:g}s" if res.timeout_seconds else "limit"
            status_text = f"[red]✗ fail (timed out after {limit_str})[/red]"
        elif res.skipped is not None:
            reason = escape_text(MESSAGES.ci.row_skipped.format(cause=res.skipped))
            status_text = f"[yellow]– {reason}[/yellow]"
        elif cached and res.passed:
            status_text = "[green]✓ pass (cached)[/green]"
        elif res.passed:
            status_text = "[green]✓ pass[/green]"
        else:
            status_text = "[red]✗ fail[/red]"
        dur_text = (
            "-"
            if res.name == "coverage" or res.skipped is not None
            else (format_duration(res.duration_seconds) if res.duration_seconds > 0 else "<0.01s")
        )
        rows.append([res.name, status_text, dur_text])

    print_table(
        title=MESSAGES.ci.ci_summary_title,
        columns=[(MESSAGES.ci.col_check, "cyan"), MESSAGES.ci.col_result, ("Duration", "dim")],
        rows=rows,
    )
    mode_text = "cached execution" if cached else "concurrent async execution"
    print_muted(f"Total Elapsed: {format_duration(total_elapsed)} ({mode_text})\n")


def _compute_before_fingerprint(
    root: Path,
    ci_options: dict[str, Any],
    *,
    is_narrowed: bool,
) -> str | None:
    """Compute the workspace fingerprint before checks execute, for full non-dry runs."""
    if is_narrowed or is_dry_run():
        return None
    from devops_cli.ci.cache import compute_workspace_fingerprint

    fp_info = compute_workspace_fingerprint(root=root, options=ci_options)
    return fp_info[0] if fp_info else None


def _try_get_ci_cache(
    root: Path,
    ci_options: dict[str, Any],
    *,
    fingerprint: str | None = None,
) -> list[CheckResult] | None:
    """Attempt fast retrieval of passing CI cache entry."""
    from devops_cli.ci.cache import compute_workspace_fingerprint, get_ci_cache

    if fingerprint is None:
        fp_info = compute_workspace_fingerprint(root=root, options=ci_options)
        if not fp_info:
            return None
        fingerprint = fp_info[0]
    entry = get_ci_cache(fingerprint=fingerprint, options=ci_options, root=root)
    if entry is None:
        return None
    return [
        CheckResult(
            name=c.name,
            display_title=c.display_title,
            passed=c.passed,
            duration_seconds=c.duration_seconds,
            stdout=c.stdout,
            stderr=c.stderr,
            skipped=c.skipped,
        )
        for c in entry.checks
    ]


def _try_save_ci_cache(
    root: Path,
    results: list[CheckResult],
    ci_options: dict[str, Any],
    *,
    before_fingerprint: str | None = None,
) -> None:
    """Persist successful CI run into cache if working tree did not change during the run."""
    from devops_cli.ci.cache import CacheRecord, CICachedCheck, record_passing_run

    cached_checks = [
        CICachedCheck(
            name=res.name,
            display_title=res.display_title,
            passed=res.passed,
            duration_seconds=res.duration_seconds,
            stdout=res.stdout,
            stderr=res.stderr,
            skipped=res.skipped,
        )
        for res in results
    ]
    recorded = record_passing_run(
        root=root,
        checks=cached_checks,
        options=ci_options,
        before_fingerprint=before_fingerprint,
    )
    if recorded is CacheRecord.TREE_CHANGED:
        print_warning(MESSAGES.ci.cache_tree_changed, safe=True)


def _try_fast_cached_ci(
    root: Path,
    ci_options: dict[str, Any],
    *,
    fingerprint: str | None = None,
    cache: bool,
    force: bool,
) -> bool:
    """Attempt fast cached CI execution, rendering summary and returning True on hit."""
    if not cache or force or is_dry_run():
        return False
    cached_results = _try_get_ci_cache(root, ci_options, fingerprint=fingerprint)
    if cached_results is None:
        return False
    print_info(MESSAGES.ci.cache_hit)
    _print_summary(cached_results, total_elapsed=0.005, cached=True)
    return True


def _warn_when_over_budget(results: list[CheckResult]) -> None:
    """Emit a workflow warning naming any check past the budget, plus pytest's slowest tests."""
    if is_dry_run() or any(res.dry_run for res in results):
        return
    over_budget = [res for res in results if res.duration_seconds > CONST_CI_TEST_BUDGET_SECONDS]
    if not over_budget:
        return
    from devops_cli.ci.diagnostics import slowest_tests
    from devops_cli.output import format_duration, write_stdout

    checks = ", ".join(
        f"{res.name} ({format_duration(res.duration_seconds)})" for res in over_budget
    )
    finding = MESSAGES.ci.test_budget_exceeded.format(
        checks=checks,
        budget=format_duration(CONST_CI_TEST_BUDGET_SECONDS),
        budget_seconds=int(CONST_CI_TEST_BUDGET_SECONDS),
    )
    write_stdout(f"::warning::{finding}\n")
    test_result = next((res for res in over_budget if res.name == "test"), None)
    if test_result is not None and test_result.stdout:
        entries = slowest_tests(test_result.stdout)
        if entries:
            print_muted(f"  {MESSAGES.ci.test_budget_slowest_tests}")
            for entry in entries:
                print_muted(f"  {entry}")


def _handle_ci_results(
    results: list[CheckResult],
    root: Path,
    ci_options: dict[str, Any],
    *,
    before_fingerprint: str | None = None,
    save_cache: bool = True,
) -> None:
    """Handle post-execution caching or failure exit.

    A passing run is recorded whatever `--cache` said. That flag decides whether an
    existing entry may be *trusted*, not whether a fresh result is worth keeping: a
    `--no-cache` run has done the full work and proved the tree, so discarding the proof
    made the next ordinary run repeat it for no reason.
    """
    if is_dry_run() or any(res.dry_run for res in results):
        return

    if all(res.passed for res in results):
        if save_cache:
            _try_save_ci_cache(root, results, ci_options, before_fingerprint=before_fingerprint)
        return

    from devops_cli.ci.cache import clear_ci_cache

    clear_ci_cache(root)
    raise typer.Exit(1)


def _run_checks_lifecycle(
    specs: Sequence[CheckSpec],
    root: Path,
    *,
    ci_options: dict[str, Any] | None = None,
    effective_fix: bool = False,
    before_fingerprint: str | None = None,
    save_cache: bool = False,
) -> None:
    """Run selected check specs through the async lifecycle, summary, budget warnings and cache handling."""
    if ci_options is None:
        ci_options = {"fix": effective_fix, "check": not effective_fix}
    start_time = clock.monotonic()
    if not is_dry_run():
        print_info("Executing CI quality gates concurrently...")
        sys.stdout.flush()
    try:
        results = asyncio.run(
            _until_stopped(
                _run_all_checks_async(
                    lint_fix=effective_fix,
                    format_fix=effective_fix,
                    docs_fix=effective_fix,
                    specs=specs,
                )
            )
        )
    except asyncio.CancelledError:
        raise typer.Exit(CONST_EXIT_CANCELLED) from None
    _print_failures(results)
    _print_summary(results, total_elapsed=clock.monotonic() - start_time)
    _warn_when_over_budget(results)
    _handle_ci_results(
        results,
        root,
        ci_options,
        before_fingerprint=before_fingerprint,
        save_cache=save_cache,
    )


_SUBCOMMANDS_WITHOUT_GATE_ROOT: Final[frozenset[str]] = frozenset({"job-time"})


def _row_name_callback(value: list[str] | str | None) -> list[str] | str | None:
    """Validate check row names in --only and --skip options."""
    if not value:
        return value
    raw_items = [value] if isinstance(value, str) else list(value)
    for item in raw_items:
        for part in item.split(","):
            name = part.strip()
            if not name:
                continue
            if name not in CHECK_ROW_NAMES:
                import difflib

                close = difflib.get_close_matches(name, CHECK_ROW_NAMES, n=3)
                hint = f" Close matches: {', '.join(close)}." if close else ""
                valid_list = ", ".join(CHECK_ROW_NAMES)
                raise typer.BadParameter(
                    f"Unknown check row: {name!r}.{hint} Valid rows: {valid_list}"
                )
    return value


@app.callback(invoke_without_command=True)
@dry_run_class("request-plan")
def all_checks(
    ctx: typer.Context,
    fix: Annotated[
        bool,
        typer.Option("--fix/--no-fix", help=HELP.ci.fix_all),
    ] = True,
    check: Annotated[
        bool,
        typer.Option("--check", help=HELP.ci.check_all),
    ] = False,
    cache: Annotated[
        bool,
        typer.Option("--cache/--no-cache", help=HELP.ci.cache),
    ] = True,
    force: Annotated[
        bool,
        typer.Option("--force", "-f", help=HELP.ci.force),
    ] = False,
    only: Annotated[
        list[str] | None,
        typer.Option(
            "--only",
            callback=_row_name_callback,
            help=f"Run only the specified check names ({', '.join(CHECK_ROW_NAMES)}). Comma-separated or repeated.",
        ),
    ] = None,
    skip: Annotated[
        list[str] | None,
        typer.Option(
            "--skip",
            callback=_row_name_callback,
            help=f"Skip the specified check names ({', '.join(CHECK_ROW_NAMES)}). Comma-separated or repeated.",
        ),
    ] = None,
    shard: Annotated[
        int,
        typer.Option("--shard", min=1, help=HELP.ci.shard),
    ] = 1,
    shards: Annotated[
        int,
        typer.Option("--shards", min=1, help=HELP.ci.shards),
    ] = 1,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Run all CI checks concurrently in parallel with non-blocking async execution."""
    if dry_run:
        set_dry_run(True)
    if shard > shards:
        raise typer.BadParameter(
            MESSAGES.ci.shard_above_total.format(shard=shard, shards=shards), param_hint="--shard"
        )
    if (
        not ctx.meta.get(CONST_CI_SUBCOMMAND_SHOWS_HELP_META_KEY)
        and ctx.invoked_subcommand not in _SUBCOMMANDS_WITHOUT_GATE_ROOT
    ):
        root = _get_project_root()
        _announce_gate_root(root)
    if ctx.invoked_subcommand is not None:
        return

    selected_specs = resolve_selected_specs(only=only, skip=skip)
    if shards > 1:
        selected_specs = _with_test_shard(selected_specs, shard=shard, shards=shards)
    # A shard proves a part of the suite, so it trusts and records no cached verdict (#3050).
    is_narrowed = bool(only or skip) or shards > 1

    effective_fix = fix and not check
    ci_options = {"fix": effective_fix, "check": check}
    before_fingerprint = _compute_before_fingerprint(root, ci_options, is_narrowed=is_narrowed)

    if not is_narrowed and _try_fast_cached_ci(
        root, ci_options, fingerprint=before_fingerprint, cache=cache, force=force
    ):
        return

    with _gate_slot(any(spec.heavy for spec in selected_specs)):
        _run_checks_lifecycle(
            selected_specs,
            root,
            ci_options=ci_options,
            effective_fix=effective_fix,
            before_fingerprint=before_fingerprint,
            save_cache=(not is_narrowed),
        )


# =============================================================================
# Individual CI Commands
# =============================================================================


def _normalize_repo_rel_path(path: Path | str, root: Path) -> str:
    """Normalize a path to a repo-relative forward-slash POSIX path."""
    p = Path(path)
    if p.is_absolute():
        try:
            return p.resolve().relative_to(root.resolve()).as_posix()
        except ValueError, OSError:
            return p.as_posix()
    return p.as_posix()


def _check_trigger_files(all_paths: set[str], fallback: bool, imports: SuiteImports) -> bool:
    """Check if any trigger files are in the changed path set."""
    from devops_cli.core.test_selection import forces_full_run

    first_trigger = next((p for p in sorted(all_paths) if forces_full_run(p, imports)), None)
    if first_trigger is None:
        return True
    if not fallback:
        print_error(
            MESSAGES.ci.selection_trigger_refusal.format(file=first_trigger),
            prefix=False,
        )
        raise typer.Exit(1)
    print_warning(MESSAGES.ci.selection_trigger_full_run.format(file=first_trigger))
    return False


def _expand_directories(paths: set[str], root: Path, imports: SuiteImports) -> set[str]:
    """The paths with each directory replaced by the files it stands for. A path that does not
    exist, and a directory that gives no file, are refused with an error that names them: running
    no test must not be a pass. A trigger file that is gone, such as a deleted conftest.py, still
    forces the full run (#2868)."""
    from devops_cli.core.test_selection import directory_modules, forces_full_run

    expanded: set[str] = set()
    for path in paths:
        if not (root / path).exists():
            if not forces_full_run(path, imports):
                print_error(MESSAGES.ci.path_not_found.format(path=path), prefix=False, safe=True)
                raise typer.Exit(1)
            expanded.add(path)
        elif not (root / path).is_dir():
            expanded.add(path)
        else:
            modules = directory_modules(path, root)
            if not modules:
                print_error(
                    MESSAGES.ci.directory_without_tests.format(directory=path),
                    prefix=False,
                    safe=True,
                )
                raise typer.Exit(1)
            expanded.update(modules)
    return expanded


def _map_test_tree_path(
    path: str,
    root: Path,
    imports: SuiteImports,
    selected_tests: set[str],
    mapped_sources: dict[str, list[str]],
    unmapped_sources: list[str],
    source_selectors: dict[str, str],
) -> None:
    """Handle a path under the tests/ directory: a test module runs itself, and a helper module
    the test modules that import it, directly or through other modules (#1312)."""
    from devops_cli.config.constants import CONST_PYTHON_FILE_SUFFIX
    from devops_cli.core.test_selection import is_test_module

    if is_test_module(path):
        if (root / path).is_file():
            selected_tests.add(path)
            mapped_sources[path] = [path]
            source_selectors[path] = "direct"
        return

    if not (root / path).is_file():
        return

    if path.endswith(CONST_PYTHON_FILE_SUFFIX):
        importing = [str(test) for test in imports.importing_tests(Path(path))]
        source_selectors[path] = "text-based selector"
        if importing:
            selected_tests.update(importing)
            mapped_sources[path] = sorted(importing)
        else:
            unmapped_sources.append(path)


def _map_src_tree_path(
    path: str,
    root: Path,
    index: Any,
    has_index: bool,
    selected_tests: set[str],
    mapped_sources: dict[str, list[str]],
    unmapped_sources: list[str],
    source_selectors: dict[str, str],
) -> None:
    """Handle a path under the src/ directory."""
    if has_index and path in index.covering_tests:
        covering = index.covering_tests[path]
        selected_tests.update(covering)
        mapped_sources[path] = sorted(covering)
        source_selectors[path] = "coverage index"
        return

    from devops_cli.core.test_selection import select_tests_for_sources

    text_sel = select_tests_for_sources([path], root)
    source_selectors[path] = "text-based selector"
    if text_sel.has_selection:
        targets = text_sel.pytest_targets()
        selected_tests.update(targets)
        mapped_sources[path] = targets
    else:
        unmapped_sources.append(path)


def _map_changed_paths(
    all_paths: set[str],
    root: Path,
    index: Any,
    has_index: bool,
    imports: SuiteImports,
) -> tuple[list[str], dict[str, list[str]], list[str], dict[str, str]]:
    """Map each candidate path under src/ or tests/ onto test targets and selectors."""
    from devops_cli.config.constants import CONST_SOURCE_ROOT_DIR, CONST_TESTS_ROOT_DIR

    selected_tests: set[str] = set()
    mapped_sources: dict[str, list[str]] = {}
    unmapped_sources: list[str] = []
    source_selectors: dict[str, str] = {}

    for raw_path in sorted(all_paths):
        path = raw_path.replace("\\", "/")
        if path.startswith(f"{CONST_TESTS_ROOT_DIR}/"):
            _map_test_tree_path(
                path,
                root,
                imports,
                selected_tests,
                mapped_sources,
                unmapped_sources,
                source_selectors,
            )
        elif path.startswith(f"{CONST_SOURCE_ROOT_DIR}/"):
            _map_src_tree_path(
                path,
                root,
                index,
                has_index,
                selected_tests,
                mapped_sources,
                unmapped_sources,
                source_selectors,
            )

    valid_targets = sorted(t for t in selected_tests if (root / t).is_file())
    return valid_targets, mapped_sources, unmapped_sources, source_selectors


def _report_selection(
    mapped_sources: dict[str, list[str]],
    unmapped_sources: list[str],
    source_selectors: dict[str, str],
) -> None:
    """Explain which tests were chosen for the supplied files, and which were not."""
    for source in sorted(mapped_sources):
        tests = mapped_sources[source]
        selector = source_selectors.get(source, "coverage index")
        selector_suffix = "" if selector == "direct" else f" ({selector})"
        print_muted(f"  {source} → {', '.join(tests)}{selector_suffix}")
    if unmapped_sources:
        print_warning(
            MESSAGES.ci.no_covering_tests.format(files=", ".join(sorted(unmapped_sources)))
        )


def _index_drift(index: Any, root: Path, imports: SuiteImports) -> tuple[list[str], bool, set[str]]:
    """The files changed since the coverage index was built; whether the index still maps them:
    not when one of them forces a full run, since that file can change what any test covers, and
    the text selector chooses until the index is rebuilt; and the helper modules under tests/
    among them that are gone, deleted or renamed away, which force the full run themselves
    (#1312)."""
    from devops_cli.ci.cache import compute_worktree_blob_hashes
    from devops_cli.core.coverage_index import compute_index_drift
    from devops_cli.core.test_selection import forces_full_run
    from devops_cli.output import format_duration

    drift_files = compute_index_drift(index, compute_worktree_blob_hashes(root))
    age_seconds = max(0.0, time.time() - index.built_at) if index.built_at > 0 else 0.0
    age_str = format_duration(age_seconds) if age_seconds > 0 else "0s"
    print_muted(MESSAGES.ci.coverage_index_age.format(age=age_str, changed_count=len(drift_files)))
    removed = {path for path in drift_files if imports.is_removed_helper(Path(path))}
    if removed:
        print_warning(MESSAGES.ci.coverage_index_helper_removed.format(file=min(removed)))
        return drift_files, False, removed
    stale = next((path for path in drift_files if forces_full_run(path, imports)), None)
    if stale is None:
        return drift_files, True, set()
    print_warning(MESSAGES.ci.coverage_index_stale.format(file=stale))
    return drift_files, False, set()


def _drift_selection(
    index: Any, root: Path, imports: SuiteImports
) -> tuple[set[str], bool, set[str]]:
    """The files changed since the coverage index was built to select beside the given ones,
    none when the index is absent or stale; whether the index maps sources; and the helper
    modules under tests/ among those files that are gone, deleted or renamed away (#1312)."""
    if index.is_empty:
        print_muted(MESSAGES.ci.coverage_index_missing)
        return set(), False, set()
    drift_files, usable, removed = _index_drift(index, root, imports)
    return (set(drift_files) if usable else set()), usable, removed


def _resolve_test_selection(
    paths: list[Path], fallback: bool
) -> tuple[list[str] | None, str | None]:
    """Map changed files onto pytest targets and resolve any `pytest-testmon` option.

    Only a trigger among the given files forces a full run; one that changed since the index
    was built makes the index stale, and the text selector maps the given files instead. A
    helper module under tests/ that is gone since then forces a full run too (#1312).

    Returns ``(targets, testmon_option)``: mapped source/helper selections use ``--testmon``,
    trigger and fallback full runs use ``--testmon-noselect``, and direct test targets or empty
    selections pass no testmon option (#7511)."""
    from devops_cli.ci.cache import resolve_coverage_index_path
    from devops_cli.core.coverage_index import load_index
    from devops_cli.core.test_selection import SuiteImports

    root = _get_project_root()
    index = load_index(resolve_coverage_index_path(root))
    imports = SuiteImports(root)
    user_paths = _expand_directories(
        {_normalize_repo_rel_path(p, root) for p in paths}, root, imports
    )
    drift, has_index, removed = _drift_selection(index, root, imports)
    all_paths = user_paths | drift

    if not _check_trigger_files(user_paths | removed, fallback, imports):
        return None, "--testmon-noselect"

    targets, mapped_sources, unmapped_sources, source_selectors = _map_changed_paths(
        all_paths, root, index, has_index, imports
    )
    _report_selection(mapped_sources, unmapped_sources, source_selectors)

    if targets:
        narrows_from_source = any(selector != "direct" for selector in source_selectors.values())
        return targets, ("--testmon" if narrows_from_source else None)

    if not unmapped_sources and not mapped_sources:
        print_muted(MESSAGES.ci.no_testable_files)
        return [], None

    if fallback:
        print_warning(MESSAGES.ci.selection_fallback)
        return None, "--testmon-noselect"

    print_error(MESSAGES.ci.selection_empty, prefix=False)
    raise typer.Exit(1)


def _build_test_cmd(
    numprocesses: str | None,
    verbose: bool,
    k: str | None,
    x: bool,
    targets: list[str] | None,
    testmon_option: str | None = None,
) -> list[str]:
    """Build the pytest command line arguments."""
    cmd = ["uv", "run", "pytest"]
    if numprocesses is not None:
        cmd.extend(["-n", numprocesses])
    if verbose:
        cmd.append("-v")
    if k:
        cmd.extend(["-k", k])
    if x:
        cmd.append("-x")
    if testmon_option:
        cmd.append(testmon_option)
    if targets:
        cmd.extend(targets)
    return cmd


def _collection_cmd(targets: list[str], keyword: str | None) -> list[str]:
    """The command that collects the tests the run selects: the run's own command, serially and
    quiet, with the same targets and `-k` filter, so the count follows what the run would run.
    A collection runs no test, so syrupy finds each snapshot of a selected module unused, and
    `--snapshot-warn-unused` keeps that from an exit 1 that hides the count (#5606)."""
    return [
        *_build_test_cmd("0", False, keyword, False, None),
        "--collect-only",
        "-q",
        _SNAPSHOT_WARN_UNUSED,
        *targets,
    ]


def _collected_test_count(targets: list[str], keyword: str | None) -> int | None:
    """The number of tests that the selection collects, which chooses the workers; None when a
    dry run collects nothing, or when the collection timed out or failed, so that the file count
    decides (#4472). pytest's exit 5 is a collection of no test, as a `-k` filter that matches
    none gives, and so a count of zero."""
    if is_dry_run():
        return None
    cmd = _collection_cmd(targets, keyword)
    try:
        result = asyncio.run(
            _run_in_own_session(
                cmd, _get_project_root(), DEFAULT_CI_TEST_COLLECTION_TIMEOUT_SECONDS, True, None
            )
        )
    except subprocess.TimeoutExpired:
        reason = f"a timeout after {DEFAULT_CI_TEST_COLLECTION_TIMEOUT_SECONDS:g}s"
    except asyncio.CancelledError:
        raise typer.Exit(CONST_EXIT_CANCELLED) from None
    else:
        if result.returncode == 0:
            from devops_cli.roadmap.implement.implement_test_form import collected_items

            return collected_items(result.stdout or "")
        if result.returncode == 5:
            return 0
        reason = f"exit code {result.returncode}"
    print_warning(
        MESSAGES.ci.test_collection_failed.format(command=shlex.join(cmd), reason=reason),
        safe=True,
    )
    return None


def _worker_cap() -> int:
    """The most workers of a narrowed run: DEFAULT_CI_TEST_NARROWED_WORKERS, or the value of
    PYTEST_XDIST_AUTO_NUM_WORKERS when it is smaller. A runner pod sets that variable to its CPU
    limit, because xdist counts the CPUs of the node, and xdist reads it only for `-n auto` or
    `-n logical`, never for the explicit `-n` of a narrowed run (#2806, #5606). xdist ignores a
    value that is no whole number, and so does this."""
    from devops_cli.roadmap.implement.implement_size import WORKERS_VARIABLE

    try:
        bound = int(os.environ.get(WORKERS_VARIABLE, ""))
    except ValueError:
        return DEFAULT_CI_TEST_NARROWED_WORKERS
    return min(DEFAULT_CI_TEST_NARROWED_WORKERS, bound)


def _narrowed_workers(targets: list[str] | None, keyword: str | None) -> str | None:
    """The `-n` of a run given none (#1669): none for the full suite, so addopts' `-n logical`
    applies; serial for a narrowed selection targeting one test module (#5612), or for no more
    than DEFAULT_CI_TEST_SERIAL_MAX_TESTS collected tests across two or more modules, where each
    xdist worker's start-up and collection cost more than it saves; and the worker cap above that
    (#4472).

    The collection is a second pytest session, so the run starts it only when its count can
    change the answer (#5606). A single target module or a cap of one worker or less is a serial
    run. Each target module collects one test at least, so more than
    DEFAULT_CI_TEST_SERIAL_MAX_TESTS target modules with no `-k` filter take the cap. When the
    collection gives no count, the number of test modules decides, up to
    DEFAULT_CI_TEST_SERIAL_MAX_FILES."""
    if targets is None:
        return None
    if len(targets) <= 1:
        return "0"
    cap = _worker_cap()
    if cap <= 1:
        return "0"
    if not keyword and len(targets) > DEFAULT_CI_TEST_SERIAL_MAX_TESTS:
        return str(cap)
    collected = _collected_test_count(targets, keyword)
    if collected is None:
        parallel = len(targets) > DEFAULT_CI_TEST_SERIAL_MAX_FILES
    else:
        parallel = collected > DEFAULT_CI_TEST_SERIAL_MAX_TESTS
    return str(cap) if parallel else "0"


def _head_seed(root: Path) -> int:
    """A shuffle seed derived from HEAD: its commit hash's leading eight hex digits."""
    result = run_subprocess(["git", "rev-parse", "HEAD"], cwd=root, quiet=True)
    if result.returncode != 0:
        print_error(MESSAGES.ci.repeat_seed_unavailable, prefix=False)
        raise typer.Exit(1)
    return int(result.stdout[:8], 16)


def _run_shuffled_repeats(
    base_cmd: list[str],
    targets: list[str] | None,
    runs: int,
    seed: int | None,
    only_run: int | None,
) -> None:
    """Run the targets `runs` times, one run after another, shuffled by pytest-randomly with
    seeds `seed` to `seed + runs - 1`, stopping at the first failure with its seed and command.
    With `only_run`, start that run alone with its own seed, so that CI starts each run of the
    same set on a runner of its own (#6564).
    """
    if targets is None:
        print_error(MESSAGES.ci.repeat_needs_targets, prefix=False)
        raise typer.Exit(1)
    first = _head_seed(_get_project_root()) if seed is None else seed
    numbered = list(enumerate(range(first, first + runs), start=1))
    if only_run is not None:
        numbered = [numbered[only_run - 1]]
    for run, run_seed in numbered:
        cmd = [*base_cmd, "-p", "randomly", f"--randomly-seed={run_seed}", *targets]
        if not _run(cmd, own_session=True):
            failed = MESSAGES.ci.repeat_failed.format(
                run=run, runs=runs, seed=run_seed, command=shlex.join(cmd)
            )
            print_error(failed, prefix=False, safe=True)
            raise typer.Exit(1)


@app.command()
@dry_run_class("request-plan")
def test(
    paths: Annotated[list[Path] | None, typer.Argument(help=HELP.ci.test_paths)] = None,
    verbose: Annotated[bool, typer.Option("--verbose", "-v", help=HELP.options.verbose)] = False,
    k: Annotated[str | None, typer.Option("-k", help=HELP.ci.filter_keyword)] = None,
    x: Annotated[bool, typer.Option("-x", help=HELP.ci.stop_fail)] = False,
    numprocesses: Annotated[
        str | None, typer.Option("-n", "--numprocesses", help=HELP.ci.num_workers)
    ] = None,
    fallback: Annotated[
        bool, typer.Option("--fallback/--no-fallback", help=HELP.ci.selection_fallback)
    ] = True,
    repeat: Annotated[
        int, typer.Option("--repeat", min=0, help=HELP.ci.repeat)
    ] = DEFAULT_CI_TEST_REPEAT_RUNS,
    seed: Annotated[int | None, typer.Option("--seed", help=HELP.ci.seed)] = None,
    only_run: Annotated[int | None, typer.Option("--run", min=1, help=HELP.ci.repeat_run)] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Run the test suite, or only the tests covering the given source files.

    Passing paths narrows the run to the tests that import or conventionally cover them,
    which is what makes this usable as a pre-commit hook on staged files.
    """
    if only_run is not None and only_run > repeat:
        raise typer.BadParameter(
            MESSAGES.ci.run_above_repeat.format(run=only_run, runs=repeat), param_hint="--run"
        )
    if dry_run:
        set_dry_run(True)
    if not _verify_python_314_environment():
        raise typer.Exit(1)

    targets: list[str] | None = None
    testmon_option: str | None = None
    if paths:
        targets, testmon_option = _resolve_test_selection(list(paths), fallback)
        if targets == []:
            return

    if k and k.startswith("-"):
        print_error("Invalid keyword filter expression.", prefix=False)
        raise typer.Exit(1)

    workers = numprocesses if numprocesses is not None else _narrowed_workers(targets, k)
    if repeat:
        base_cmd = _build_test_cmd(workers, verbose, k, x, None)
        if workers not in (None, "0"):
            base_cmd.extend(_REPEAT_SCHEDULING)
        _run_shuffled_repeats(base_cmd, targets, repeat, seed, only_run)
        return

    cmd = _build_test_cmd(workers, verbose, k, x, targets, testmon_option=testmon_option)
    with _gate_slot(workers is None):
        passed = _run(cmd, own_session=True)
    if not passed:
        raise typer.Exit(1)


def _handle_coverage_index_build(cmd: list[str]) -> None:
    """Execute full test suite with coverage contexts and persist coverage reverse index."""
    root = _get_project_root()
    index_cmd = list(cmd)
    index_cmd.append("--cov-context=test")

    if is_dry_run():
        _run(index_cmd, env={"COVERAGE_CORE": "ctrace"})
        return

    from devops_cli.ci.cache import compute_worktree_blob_hashes, resolve_coverage_index_path
    from devops_cli.core.coverage_index import (
        build_index_from_coverage,
        filter_coverage_source_hashes,
        save_index,
    )

    hashes_before = filter_coverage_source_hashes(compute_worktree_blob_hashes(root))
    env = {"COVERAGE_CORE": "ctrace"}
    if not _run(index_cmd, env=env, timeout=DEFAULT_CI_COVERAGE_INDEX_TIMEOUT_SECONDS):
        raise typer.Exit(1)

    hashes_after = filter_coverage_source_hashes(compute_worktree_blob_hashes(root))
    if hashes_before != hashes_after:
        all_keys = set(hashes_before.keys()) | set(hashes_after.keys())
        changed = sorted(k for k in all_keys if hashes_before.get(k) != hashes_after.get(k))
        print_error(
            MESSAGES.ci.coverage_index_tree_changed.format(files=", ".join(changed)),
            prefix=False,
        )
        raise typer.Exit(1)

    t0 = time.perf_counter()
    coverage_db = root / ".data" / ".coverage"
    if not coverage_db.is_file() and (root / ".coverage").is_file():
        coverage_db = root / ".coverage"

    index = build_index_from_coverage(
        coverage_db, root, source_hashes=hashes_after, built_at=time.time()
    )
    destination = resolve_coverage_index_path(root)
    save_index(index, destination)
    elapsed = time.perf_counter() - t0
    print_info(
        MESSAGES.ci.coverage_index_saved.format(duration=f"{elapsed:.2f}s"),
        safe=True,
    )


@app.command()
@dry_run_class("request-plan")
def coverage(
    html: Annotated[bool, typer.Option("--html", help=HELP.ci.html_report)] = False,
    build_index: Annotated[
        bool,
        typer.Option("--build-index", help=HELP.ci.build_index),
    ] = False,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Run pytest with parallel code coverage analysis over src/."""
    if dry_run:
        set_dry_run(True)
    if not _verify_python_314_environment():
        raise typer.Exit(1)
    spec = get_check_spec("test")
    cmd = list(spec.cmd)
    if html:
        cmd.append("--cov-report=html")
    with _gate_slot(True):
        if build_index:
            _handle_coverage_index_build(cmd)
            return
        passed = _run(cmd)
    if not passed:
        raise typer.Exit(1)


@app.command()
@dry_run_class("request-plan")
def lint(
    fix: Annotated[bool, typer.Option("--fix/--no-fix", help=HELP.ci.auto_fix)] = True,
    check: Annotated[
        bool,
        typer.Option("--check", help=HELP.ci.lint_check),
    ] = False,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Run ruff linter across the project, automatically applying fixes by default."""
    if dry_run:
        set_dry_run(True)
    if not _verify_python_314_environment():
        raise typer.Exit(1)
    spec = get_check_spec("lint")
    cmd = spec.fix_cmd if (fix and not check and spec.fix_cmd) else spec.cmd
    if not _run(cmd):
        raise typer.Exit(1)


@app.command(name="format")
@dry_run_class("request-plan")
def fmt(
    check: Annotated[
        bool,
        typer.Option("--check", help=HELP.ci.format_check),
    ] = False,
    fix: Annotated[bool, typer.Option("--fix/--no-fix", help=HELP.ci.format_fix)] = True,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Format codebase with ruff format (or verify in check-only mode with --check)."""
    if dry_run:
        set_dry_run(True)
    if not _verify_python_314_environment():
        raise typer.Exit(1)
    spec = get_check_spec("format")
    cmd = spec.cmd if (check or not fix) else (spec.fix_cmd or spec.cmd)
    if not _run(cmd):
        raise typer.Exit(1)


@app.command()
@dry_run_class("request-plan")
def typecheck(
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Run mypy static type-checker strictly targeting Python 3.14 over src/."""
    if dry_run:
        set_dry_run(True)
    if not _verify_python_314_environment():
        raise typer.Exit(1)
    spec = get_check_spec("typecheck")
    if not _run(spec.cmd):
        raise typer.Exit(1)


@app.command()
@dry_run_class("request-plan")
def audit(
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Run uv audit and osv-scanner to check for known package vulnerabilities."""
    if dry_run:
        set_dry_run(True)
    if not _verify_python_314_environment():
        raise typer.Exit(1)
    if not _run_audits():
        raise typer.Exit(1)


@app.command()
@dry_run_class("request-plan")
def security(
    severity: Annotated[
        str,
        typer.Option("--severity", "-s", help=HELP.ci.min_severity),
    ] = DEFAULT_BANDIT_SEVERITY,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Run bandit static security analysis over src/ at low severity and over tests/ at --severity."""
    if dry_run:
        set_dry_run(True)
    if not _verify_python_314_environment():
        raise typer.Exit(1)
    passed = [_run(cmd) for cmd in _bandit_cmds(severity)]
    if not all(passed):
        raise typer.Exit(1)


@app.command()
@dry_run_class("request-plan")
def actionlint(
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Run actionlint to validate GitHub Actions workflows for syntax and schema errors."""
    if dry_run:
        set_dry_run(True)
    if not _verify_python_314_environment():
        raise typer.Exit(1)
    if not dry_run and shutil.which("actionlint") is None:
        print_error(
            "actionlint is not on PATH. The devcontainer image provides it. "
            "For other hosts, install it from https://github.com/kjanat/actionlint "
            "or the actionlint install page."
        )
        raise typer.Exit(1)
    spec = get_check_spec("actionlint")
    if not _run(spec.cmd):
        raise typer.Exit(1)


@app.command()
@dry_run_class("request-plan")
def docs(
    fix: Annotated[
        bool,
        typer.Option("--fix", help=HELP.ci.docs_fix),
    ] = False,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Verify (or update with --fix) that documentation is up to date with CLI commands and configuration."""
    if dry_run:
        set_dry_run(True)
    if not _verify_python_314_environment():
        raise typer.Exit(1)
    spec = get_check_spec("docs")
    if fix and spec.fix_cmd:
        if not _run(spec.fix_cmd):
            raise typer.Exit(1)
    if not _run(spec.cmd):
        raise typer.Exit(1)


@app.command(name="uv-check")
@dry_run_class("request-plan")
def uv_check(
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Run uv check for fast static type checking and project validation."""
    if dry_run:
        set_dry_run(True)
    if not _verify_python_314_environment():
        raise typer.Exit(1)
    spec = get_check_spec("uv-check")
    if not _run(spec.cmd):
        raise typer.Exit(1)


@app.command()
@dry_run_class("request-plan")
def lockfile(
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Verify lockfile consistency and freshness via uv lock --check."""
    if dry_run:
        set_dry_run(True)
    if not _verify_python_314_environment():
        raise typer.Exit(1)
    spec = get_check_spec("lockfile")
    if not _run(spec.cmd):
        raise typer.Exit(1)


@app.command()
@dry_run_class("request-plan")
def build(
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Build the wheel and the sdist via uv build."""
    if dry_run:
        set_dry_run(True)
    if not _verify_python_314_environment():
        raise typer.Exit(1)
    spec = get_check_spec("build")
    if not _run(spec.cmd):
        raise typer.Exit(1)


@app.command()
@dry_run_class("request-plan")
def outdated(
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Display outdated dependencies and packages via uv tree --outdated."""
    if dry_run:
        set_dry_run(True)
    if not _verify_python_314_environment():
        raise typer.Exit(1)
    spec = get_check_spec("outdated")
    if not _run(spec.cmd):
        raise typer.Exit(1)


@app.command()
@dry_run_class("request-plan")
def freshness(
    report: Annotated[
        Path | None,
        typer.Option("--report", help=HELP.ci.freshness_report),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Parse a Renovate JSON file report and export dependency freshness gauges."""
    if dry_run or is_dry_run():
        render_dry_run_result(
            command="devops ci freshness",
            action="export_renovate_freshness",
            details={"report": str(report) if report is not None else None},
        )
        return

    if report is None:
        print_error("--report is required.", prefix=False)
        raise typer.Exit(1)

    from devops_cli.ci.renovate import RenovateReportError, emit_renovate_freshness

    try:
        result = emit_renovate_freshness(report)
    except RenovateReportError as exc:
        print_error(str(exc), prefix=False)
        raise typer.Exit(1) from exc

    print_success(
        f"Exported freshness metrics for {len(result.oldest_pending_seconds)} repositories "
        f"({len(result.managers)} manager series)."
    )


@app.command()
@dry_run_class("request-plan")
def devcontainer(
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Validate devcontainer manifest configuration syntax."""
    if dry_run:
        set_dry_run(True)
    if not _verify_python_314_environment():
        raise typer.Exit(1)
    spec = get_check_spec("devcontainer")
    if not _run(spec.cmd):
        raise typer.Exit(1)


@app.command()
@dry_run_class("request-plan")
def deps(
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Validate dependency hygiene and imports via deptry."""
    if dry_run:
        set_dry_run(True)
    if not _verify_python_314_environment():
        raise typer.Exit(1)
    spec = get_check_spec("deps")
    if not _run(spec.cmd):
        raise typer.Exit(1)


@app.command(name="test-settings")
@dry_run_class("request-plan")
def test_settings(
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Verify test configuration settings and environment variables."""
    if dry_run:
        set_dry_run(True)
    if not _verify_python_314_environment():
        raise typer.Exit(1)
    spec = get_check_spec("test-settings")
    if not _run(spec.cmd):
        raise typer.Exit(1)


@app.command()
@dry_run_class("request-plan")
def maintain(
    fix: Annotated[
        bool,
        typer.Option("--fix", help=HELP.ci.fix_sync),
    ] = False,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Run automated toolchain, dependency freshness, and lockfile maintenance checks."""
    if dry_run or is_dry_run():
        render_dry_run_result(
            command="devops ci maintain",
            action="run_maintenance_checks",
            details={
                "lockfile_status": "VALID",
                "dependency_freshness": "UP_TO_DATE",
                "devcontainer_manifest": "VALID",
            },
        )
        return

    if not _verify_python_314_environment():
        raise typer.Exit(1)

    print_info("Running toolchain and dependency maintenance checks...", prefix=False)

    if fix:
        print_info("Synchronizing dependencies and lockfile with 'uv lock'...", prefix=False)
        if not _run(["uv", "lock"]):
            raise typer.Exit(1)

    # 1. Lockfile consistency check
    if not _run(["uv", "lock", "--check"]):
        print_error(
            "Lockfile is out of sync with pyproject.toml. Run 'uv lock' or 'devops ci maintain --fix'.",
            prefix=False,
        )
        raise typer.Exit(1)

    # 2. Dependency security audit, by the `audit` check's own commands
    if not _run_audits():
        raise typer.Exit(1)

    print_success("Toolchain and lockfile maintenance checks passed.")


_MUTMUT = ["uv", "run", "mutmut"]
_MUTMUT_RESULTS = [*_MUTMUT, "results", "--all", "true"]


def _capture(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    """Run a command in the checked tree as `_run` would, returning its captured output."""
    argv = list(_planned_request_for_cmd(cmd).argv)
    completed: subprocess.CompletedProcess[str] = run_subprocess(
        argv, cwd=_get_project_root(), capture_output=True, env=_GATE_ROW_ENV
    )
    return completed


def _plan_mutation(run_cmd: list[str]) -> None:
    """The dry run's requests: the mutmut run, its results, and a show for each survivor."""
    requests = [
        _planned_request_for_cmd(run_cmd, env=_GATE_ROW_ENV),
        _planned_request_for_cmd(_MUTMUT_RESULTS, env=_GATE_ROW_ENV),
        _planned_request_for_cmd(
            [*_MUTMUT, "show", "<mutant>"], env=_GATE_ROW_ENV, repeat="each surviving mutant"
        ),
    ]
    render_request_plan(MESSAGES.ci.ci_dry_run_heading, requests)


def _report_mutation(results_text: str, targets: Sequence[MutationTarget]) -> None:
    """Show each surviving mutant of the targets with its diff, then the status counts."""
    from devops_cli.ci.mutate import tally

    report = tally(results_text, targets)
    for mutant, target in report.survivors:
        location = MESSAGES.ci.mutate_survivor.format(
            path=target.path, line=target.line, qualname=target.qualname
        )
        print_warning(location, prefix=False, safe=True)
        write_stdout(_capture([*_MUTMUT, "show", mutant]).stdout)
    counts = ", ".join(f"{status} {count}" for status, count in report.counts.items())
    print_info(MESSAGES.ci.mutate_counts.format(counts=counts), prefix=False, safe=True)


@app.command(help=HELP.ci.mutate)
@dry_run_class("request-plan")
def mutate(
    paths: Annotated[list[Path] | None, typer.Argument(help=HELP.ci.mutate_paths)] = None,
    changed: Annotated[bool, typer.Option("--changed", help=HELP.ci.mutate_changed)] = False,
    base: Annotated[
        str, typer.Option("--base", "-b", help=HELP.options.base_branch)
    ] = CONST_GIT_MAIN_BRANCH,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Mutation-test the selected functions with mutmut and show what survives (#853)."""
    if not (paths or changed):
        print_error(MESSAGES.ci.mutate_needs_target, prefix=False)
        raise typer.Exit(2)
    if dry_run:
        set_dry_run(True)
    if not _verify_python_314_environment():
        raise typer.Exit(1)
    from devops_cli.ci.mutate import prepare_mutants_tree, select_targets

    targets = select_targets(_get_project_root(), paths or [], changed=changed, base=base)
    if not targets:
        print_muted(MESSAGES.ci.mutate_nothing)
        return
    run_cmd = [*_MUTMUT, "run", *(glob for target in targets for glob in target.run_globs)]
    if is_dry_run():
        _plan_mutation(run_cmd)
        return
    prepare_mutants_tree(_get_project_root())
    if not _run(run_cmd, timeout=DEFAULT_CI_MUTATE_TIMEOUT_SECONDS):
        raise typer.Exit(1)
    results = _capture(_MUTMUT_RESULTS)
    if results.returncode != 0:
        write_stderr(results.stderr)
        raise typer.Exit(1)
    _report_mutation(results.stdout, targets)


def _append_step_summary(text: str) -> None:
    """Append `text` to `$GITHUB_STEP_SUMMARY` when running in GitHub Actions."""
    if (summary_env := os.environ.get("GITHUB_STEP_SUMMARY")) and (
        summary_path := Path(summary_env)
    ).parent.is_dir():
        with summary_path.open("a", encoding="utf-8") as handle:
            handle.write(f"{text}\n")


@app.command(name="job-time", help=HELP.ci.job_time)
@dry_run_class("request-plan")
def job_time(
    repo: Annotated[str | None, typer.Option("--repo", "-R", help=HELP.ci.job_time_repo)] = None,
    job: Annotated[str | None, typer.Option("--job", help=HELP.ci.job_time_job)] = None,
    workflow: Annotated[
        str | None, typer.Option("--workflow", help=HELP.ci.job_time_workflow)
    ] = None,
    branch: Annotated[
        str | None, typer.Option("--branch", "-b", help=HELP.ci.job_time_branch)
    ] = None,
    runs: Annotated[
        int | None,
        typer.Option("--runs", min=1, max=DEFAULT_CI_JOB_TIME_MAX_RUNS, help=HELP.ci.job_time_runs),
    ] = None,
    limit: Annotated[
        float | None, typer.Option("--limit", min=1, help=HELP.ci.job_time_limit)
    ] = None,
    file_issue: Annotated[
        bool, typer.Option("--file-issue", help=HELP.ci.job_time_file_issue)
    ] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Fail when the last runs of a CI job averaged more than the limit (#2699), and with
    `--file-issue` write the report into its P0 issue or file one (#5247, #6199)."""
    from devops_cli.ci.job_time import (
        check_job_times,
        job_time_checks,
        job_time_reads,
        raise_alarm,
    )
    from devops_cli.core.repo import find_repo_root, get_repo_origin_name

    target = repo or get_repo_origin_name(find_repo_root(Path.cwd()))
    if target is None:
        print_error(MESSAGES.ci.job_time_no_repo)
        raise typer.Exit(1)
    checks = job_time_checks(
        workflow=workflow,
        branch=branch,
        job=job,
        runs=runs,
        limit_seconds=limit,
    )
    if dry_run or is_dry_run():
        for group in job_time_reads(checks):
            _render_job_time_plan(target, group, file_issue=file_issue)
        return
    from devops_cli.github.session import get_github_session

    client = get_github_session().client
    failed = False
    for check, report in zip(checks, check_job_times(client, target, checks), strict=True):
        _print_job_time_report(report, workflow=check.workflow, branch=check.branch)
        if file_issue and report.complete and not report.passes:
            alarm = raise_alarm(
                client, target, report, workflow=check.workflow, branch=check.branch
            )
            _print_alarm(alarm, repo=target)
        if not report.passes:
            failed = True
    if failed:
        raise typer.Exit(1)


def _print_alarm(alarm: Alarm, *, repo: str) -> None:
    """Say which issue now holds the breach, and whether this run filed it."""
    said = MESSAGES.ci.job_time_issue_filed if alarm.filed else MESSAGES.ci.job_time_issue_updated
    print_info(said.format(repo=repo, number=alarm.number), safe=True)


def _render_job_time_plan(repo: str, group: Sequence[JobTimeCheck], *, file_issue: bool) -> None:
    """List the requests of one read of `job-time` without making them (#412). The checks of
    `group` share the workflow, the branch and the count, so one read serves them (#6734)."""
    first = group[0]
    base = f"/repos/{repo}/actions"
    planned = [
        PlannedRequest(method="GET", target=f"{base}/workflows/{first.workflow}/runs"),
        PlannedRequest(
            method="GET",
            target=f"{base}/runs/<run_id>/jobs",
            repeat=(
                f"for each run, until {first.runs} runs hold each job ended, "
                f"at most {DEFAULT_CI_JOB_TIME_MAX_RUNS} runs"
            ),
        ),
    ]
    if file_issue:
        from devops_cli.ci.job_time import ALARM_MARKER

        over = "the mean of a job is over the limit"
        planned += [
            PlannedRequest(
                method="GET",
                target=f'/search/issues?q="{ALARM_MARKER}" in:body is:issue repo:{repo}',
                condition=over,
            ),
            PlannedRequest(
                method="GET",
                target=f"/repos/{repo}/issues/<number>",
                condition=f"{over} and an open issue holds the alarm of that job",
            ),
            PlannedRequest(
                method="PATCH",
                target=f"/repos/{repo}/issues/<number>",
                stdin='{"body": "<the body with the report of this run>"}',
                condition="the body of that issue does not hold the report of this run",
            ),
            PlannedRequest(
                method="POST",
                target=f"/repos/{repo}/issues",
                condition=f"{over} and no open issue holds the alarm of that job",
            ),
        ]
    render_request_plan(
        MESSAGES.ci.job_time_dry_run_heading.format(
            jobs=", ".join(check.job for check in group),
            workflow=first.workflow,
            branch=first.branch,
        ),
        planned,
    )


@app.command(name="durations", help=HELP.ci.durations)
@dry_run_class("request-plan")
def durations(
    repo: Annotated[str | None, typer.Option("--repo", "-R", help=HELP.ci.job_time_repo)] = None,
    workflow: Annotated[
        str, typer.Option("--workflow", help=HELP.ci.job_time_workflow)
    ] = CONST_CI_WORKFLOW_FILE,
    branch: Annotated[
        str, typer.Option("--branch", "-b", help=HELP.ci.job_time_branch)
    ] = CONST_GIT_MAIN_BRANCH,
    runs: Annotated[
        int,
        typer.Option(
            "--runs", min=1, max=DEFAULT_CI_JOB_TIME_MAX_RUNS, help=HELP.ci.durations_runs
        ),
    ] = DEFAULT_CI_JOB_TIME_RUNS,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Write the recorded seconds of each test module from the shard reports of CI (#5247)."""
    from devops_cli.core.repo import find_repo_root, get_repo_origin_name

    root = _get_project_root()
    target = repo or get_repo_origin_name(find_repo_root(Path.cwd()))
    if target is None:
        print_error(MESSAGES.ci.job_time_no_repo)
        raise typer.Exit(1)
    if dry_run or is_dry_run():
        _render_durations_plan(target, workflow=workflow, branch=branch, runs=runs)
        return
    from devops_cli.ci.durations import record_durations, write_durations
    from devops_cli.core.test_selection import directory_modules
    from devops_cli.github.session import get_github_session

    record = record_durations(
        get_github_session().client,
        target,
        workflow=workflow,
        branch=branch,
        job=CONST_CI_TEST_JOB_NAME,
        runs=runs,
        modules=frozenset(directory_modules(CONST_TESTS_ROOT_DIR, root)),
    )
    if not record.runs:
        print_error(MESSAGES.ci.durations_none.format(workflow=workflow, branch=branch))
        raise typer.Exit(1)
    write_durations(root, record.durations)
    print_success(
        MESSAGES.ci.durations_written.format(
            modules=len(record.durations),
            runs=len(record.runs),
            path=CONST_CI_TEST_DURATIONS_PATH,
        )
    )


def _render_durations_plan(repo: str, *, workflow: str, branch: str, runs: int) -> None:
    """List the requests of `durations` without making them (#412)."""
    from devops_cli.ci.durations import SHARD_ARTIFACT_PREFIX

    base = f"/repos/{repo}/actions"
    each = f"for each of the last {runs} runs that hold an ended {CONST_CI_TEST_JOB_NAME}"
    render_request_plan(
        MESSAGES.ci.durations_dry_run_heading.format(
            workflow=workflow, branch=branch, path=CONST_CI_TEST_DURATIONS_PATH
        ),
        [
            PlannedRequest(method="GET", target=f"{base}/workflows/{workflow}/runs"),
            PlannedRequest(method="GET", target=f"{base}/runs/<run_id>/jobs", repeat=each),
            PlannedRequest(method="GET", target=f"{base}/runs/<run_id>/artifacts", repeat=each),
            PlannedRequest(
                method="RUN",
                target="gh run download",
                argv=(
                    "gh",
                    "run",
                    "download",
                    "<run_id>",
                    "--repo",
                    repo,
                    "--dir",
                    "<temporary folder>",
                    "--pattern",
                    f"{SHARD_ARTIFACT_PREFIX}*",
                ),
                condition="the run still holds a shard artifact",
                repeat=each,
            ),
        ],
    )


def _print_job_time_report(report: JobTimeReport, *, workflow: str, branch: str) -> None:
    """Show the seconds of each run read, then say whether the mean is inside the limit."""
    print_table(
        title=MESSAGES.ci.job_time_title.format(job=report.job, workflow=workflow, branch=branch),
        columns=["Run ID", "Seconds", "Queue seconds"],
        rows=[
            [str(run.run_id), f"{run.seconds:.0f}", f"{run.queue_seconds:.0f}"]
            for run in report.runs
        ],
    )
    if not report.complete:
        print_error(
            MESSAGES.ci.job_time_short.format(
                found=len(report.runs),
                wanted=report.wanted,
                job=report.job,
                workflow=workflow,
                branch=branch,
                max_runs=DEFAULT_CI_JOB_TIME_MAX_RUNS,
            )
        )
        return
    figures = {
        "count": report.wanted,
        "job": report.job,
        "mean": report.mean_seconds,
        "limit": report.limit_seconds,
    }
    queue = MESSAGES.ci.job_time_queue.format(job=report.job, queue=report.mean_queue_seconds)
    print_info(queue, safe=True)
    if report.passes:
        print_success(MESSAGES.ci.job_time_ok.format(**figures))
    else:
        print_error(MESSAGES.ci.job_time_over.format(**figures))


@app.command(name="fail-to-pass", help=HELP.ci.fail_to_pass)
@dry_run_class("request-plan")
def fail_to_pass(
    base: Annotated[
        str, typer.Option("--base", "-b", help=HELP.options.base_branch)
    ] = CONST_GIT_MAIN_BRANCH,
    head: Annotated[str, typer.Option("--head", help=HELP.ci.fail_to_pass_head)] = "HEAD",
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Replay changed tests against the merge-base tree to prove a fix's tests fail on base (#844)."""
    if dry_run or is_dry_run():
        from devops_cli.ci.fail_to_pass import plan_fail_to_pass

        render_request_plan(
            MESSAGES.ci.fail_to_pass_dry_run_heading,
            plan_fail_to_pass(base, head),
            [MESSAGES.dry_run.placeholders_note],
        )
        return
    if not _verify_python_314_environment():
        raise typer.Exit(1)
    from devops_cli.ci.fail_to_pass import format_fail_to_pass_report, run_fail_to_pass

    report = run_fail_to_pass(_get_project_root(), base=base, head=head)
    output = format_fail_to_pass_report(report)
    _append_step_summary(output)
    if not report.satisfied:
        # Written raw: pytest's output in the report is neither markup nor emoji codes (#1669).
        write_stderr(f"{output}\n")
        raise typer.Exit(1)
    print_info(output, prefix=False, safe=True)


def _row_command(name: str) -> Callable[..., None]:
    """Generate a subcommand callback for one row of the check registry."""

    @dry_run_class("request-plan")
    def command(
        dry_run: Annotated[
            bool,
            typer.Option("--dry-run", help=HELP.options.dry_run),
        ] = False,
    ) -> None:
        if dry_run:
            set_dry_run(True)
        root = _get_project_root()
        spec = get_check_spec(name)
        with _gate_slot(spec.heavy):
            _run_checks_lifecycle([spec], root, save_cache=False)

    command.__name__ = name.replace("-", "_")
    command.__doc__ = _row_help(name)
    return command


def _register_row_commands() -> None:
    """Register one generated subcommand for each row that has no hand-written command."""
    existing = {
        c.name or (c.callback.__name__ if c.callback else "") for c in app.registered_commands
    }
    for name in CHECK_ROW_NAMES:
        if name not in existing:
            cmd = _row_command(name)
            app.command(name=name, help=_row_help(name))(cmd)


_register_row_commands()
