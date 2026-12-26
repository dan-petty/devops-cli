"""FastMCP child-process command dispatcher and resource subscriptions."""

from __future__ import annotations

import logging
import subprocess
import sys
import threading
import time
from contextvars import ContextVar
from typing import Final, Protocol

from devops_cli.config.constants import (
    CONST_DEVOPS_CLI_ENTRY_MODULE,
    CONST_MCP_CALL_ENV,
    CONST_MCP_CHILD_COLUMNS,
)
from devops_cli.config.defaults import (
    DEFAULT_MCP_MAX_CONCURRENT_COMMANDS,
    DEFAULT_MCP_TF_INTERRUPT_GRACE_SECONDS,
    DEFAULT_MCP_TOOL_SHORT_TIMEOUT_SECONDS,
)
from devops_cli.core import clock
from devops_cli.core.command_resolver import resolve_command_path
from devops_cli.core.process import run_subprocess
from devops_cli.exceptions import ValidationError
from devops_cli.lang import ERRORS

logger = logging.getLogger(__name__)

# True for a call whose caller parses the answer, as the client of the brain endpoint does. A command
# that succeeds then answers with its stdout alone (#11799).
stdout_is_the_answer: Final[ContextVar[bool]] = ContextVar(
    "mcp_stdout_is_the_answer", default=False
)


# Nothing derived from a dispatched command reaches a log record here. This dispatcher
# runs arbitrary `devops` command lines and some carry a credential as an argument --
# `gh secret set NAME VALUE`, a token passed as a flag -- so logging the argument list
# wrote that credential out in clear text. CodeQL reported it as three high-severity
# `py/clear-text-logging-sensitive-data` alerts, and they blocked the v0.2.22 release.
#
# Masking the values first did not resolve it and made it worse: the sanitizer is not a
# barrier CodeQL recognises, so each masked argument became another flagged expression and
# three alerts became six. An exception's class and a duration carry the diagnostic weight
# -- which site failed, what kind of failure, how long it took -- without carrying data
# that came from the caller.


# ── Resource Subscriptions ───────────────────────────────────────────────────


class ResourceSubscriptionManager:
    """Publisher for dynamic MCP resource updates (resource://)."""

    def notify(self, resource_uri: str, content: str) -> int:
        """Publish updated content for the URI when subscribers exist."""
        return 0


# ── Child-Process Command Dispatcher ─────────────────────────────────────────


def devops_sub_args(cmd: list[str]) -> list[str]:
    """Return the arguments after `devops` in `cmd` (`uv run devops ...` or `devops ...`).

    The dispatcher runs only the `devops` command line. Any other program is refused and
    nothing starts. An argument with a NUL byte is refused too: no process can take it.
    """
    if any("\x00" in part for part in cmd):
        raise ValidationError(ERRORS.mcp.nul_byte_in_command, field="cmd")
    if len(cmd) >= 3 and cmd[0] == "uv" and cmd[1] == "run" and cmd[2] == "devops":
        return cmd[3:]
    if len(cmd) >= 1 and cmd[0] == "devops":
        return cmd[1:]
    raise ValidationError(
        ERRORS.mcp.not_a_devops_command.format(program=cmd[0] if cmd else ""),
        field="cmd",
    )


def _combine_output_parts(*parts: str) -> str:
    """Combine distinct non-empty output strings maintaining order, stripping trailing spaces."""
    combined: list[str] = []
    for part in parts:
        cleaned = "\n".join(line.rstrip() for line in part.splitlines()).strip()
        if cleaned and cleaned not in combined:
            combined.append(cleaned)
    return "\n".join(combined).strip()


def _output_of(sub_args: list[str], result: subprocess.CompletedProcess[str]) -> str:
    """The text that the call returns: both streams, or stdout alone for a caller that parses the
    answer of a command that succeeded. The log then holds the count of the other lines, and none
    of their text."""
    stdout, stderr = result.stdout or "", result.stderr or ""
    if stderr and result.returncode == 0 and stdout_is_the_answer.get():
        logger.warning(
            "Dispatch of %s wrote %d lines to stderr",
            resolve_command_path(sub_args)[0],
            len(stderr.splitlines()),
        )
        return _combine_output_parts(stdout)
    return _combine_output_parts(stdout, stderr)


def _check_cancelled() -> None:
    """Poll the MCP SDK / AnyIO cancellation signal; outside an AnyIO worker thread, do nothing."""
    from anyio.from_thread import check_cancelled

    try:
        check_cancelled()
    except RuntimeError:
        return


def _child_argv(sub_args: list[str]) -> list[str]:
    """The argv that runs one `devops` command line in a child process of this interpreter. A Python
    warning of a library is for a developer, so it is no part of the answer of a tool (#11799)."""
    return [sys.executable, "-P", "-W", "ignore", "-m", CONST_DEVOPS_CLI_ENTRY_MODULE, *sub_args]


class McpDispatcher(Protocol):
    """The seam between an MCP tool and the CLI: one `devops` argv in, an exit code and text out.

    `SubprocessDispatcher` is the real one. A test installs a fake with `install_mcp_dispatcher`.
    """

    @property
    def subscriptions(self) -> ResourceSubscriptionManager:
        """The subscribers of the `resource://` URIs that a tool refreshes."""
        ...

    def dispatch(
        self,
        cmd: list[str],
        timeout: float = DEFAULT_MCP_TOOL_SHORT_TIMEOUT_SECONDS,
        env: dict[str, str] | None = None,
    ) -> tuple[int, str]:
        """Run the `devops` command line `cmd` and return its exit code and its output."""
        ...


class SubprocessDispatcher:
    """Command dispatcher that runs each devops-cli tool call in a child process.

    A timeout stops the child and its descendants, so no command outlives its call and no
    thread, environment or file descriptor of one call reaches the next (#8518).
    """

    def __init__(self, max_commands: int = DEFAULT_MCP_MAX_CONCURRENT_COMMANDS) -> None:
        self._subscriptions = ResourceSubscriptionManager()
        self._max_commands = max_commands
        self._slots = threading.BoundedSemaphore(max_commands)

    @property
    def max_commands(self) -> int:
        """The most commands that run at the same time."""
        return self._max_commands

    @property
    def subscriptions(self) -> ResourceSubscriptionManager:
        return self._subscriptions

    def dispatch(
        self,
        cmd: list[str],
        timeout: float = DEFAULT_MCP_TOOL_SHORT_TIMEOUT_SECONDS,
        env: dict[str, str] | None = None,
    ) -> tuple[int, str]:
        """Run a `devops` command in a child process. Any other program raises `ValidationError`.

        The wait for a free slot counts against `timeout`, and the child gets the rest, so a call
        takes at most its timeout plus the time that a timed-out child takes to stop (#9765). A
        call that gets no slot within its timeout starts no child and returns 124.
        """
        sub_args = devops_sub_args(cmd)
        target = " ".join(cmd) if cmd else f"devops {' '.join(sub_args)}"
        wait_start: float | None = None
        if not self._slots.acquire(blocking=False):
            wait_start = clock.monotonic()
            if not self._slots.acquire(timeout=timeout):
                logger.warning(
                    "Dispatch of %s found no free slot within %.2fs",
                    resolve_command_path(sub_args)[0],
                    timeout,
                )
                return 124, f"No command slot was free within {timeout} seconds: {target}"
        try:
            if wait_start is not None:
                remaining = max(timeout - (clock.monotonic() - wait_start), 0.0)
                if remaining <= 0:
                    logger.warning(
                        "Dispatch of %s found no free slot within %.2fs",
                        resolve_command_path(sub_args)[0],
                        timeout,
                    )
                    return 124, f"No command slot was free within {timeout} seconds: {target}"
            else:
                remaining = timeout
            start_t = time.perf_counter()
            try:
                result = self._run_child(sub_args, env=env, timeout=remaining)
            except subprocess.TimeoutExpired as exc:
                logger.warning(
                    "Dispatch of %s timed out after %.2fs: %s",
                    resolve_command_path(sub_args)[0],
                    timeout,
                    type(exc).__name__,
                )
                return 124, f"Command timed out after {timeout} seconds: {target}"
            except OSError as exc:
                path = resolve_command_path(sub_args)[0]
                logger.warning("Dispatch of %s could not start: %s", path, type(exc).__name__)
                return 1, f"Could not start {path}: {type(exc).__name__}: {exc}"

            logger.debug("Dispatch finished in %.2fms", (time.perf_counter() - start_t) * 1000)
            out = _output_of(sub_args, result)
            fallback = "Success" if result.returncode == 0 else "no output captured"
            return result.returncode, out or fallback
        finally:
            self._slots.release()

    def _run_child(
        self, sub_args: list[str], *, env: dict[str, str] | None, timeout: float
    ) -> subprocess.CompletedProcess[str]:
        """Start one `devops_cli.entry` child and return its finished process.

        The request is a local read so that a dry-run parent still starts the child: without
        the mark the runner plans the whole call, starts no child and answers empty output, so
        no tool would run in a dry-run parent, not even a read-only one. The child reads
        `DEVOPS_CLI_DRY_RUN` through `isolate_env=False` and plans its own writes.

        A stop of `tf apply` interrupts the child first and waits for it: the child then lets
        `tofu` save its state.
        """
        return run_subprocess(
            _child_argv(sub_args),
            input="",
            env={
                **(env or {}),
                CONST_MCP_CALL_ENV: "1",
                "COLUMNS": str(CONST_MCP_CHILD_COLUMNS),
            },
            timeout=timeout,
            isolate_env=False,
            local_read=True,
            capture_output=True,
            text=True,
            cancel_probe=_check_cancelled,
            interrupt_grace=DEFAULT_MCP_TF_INTERRUPT_GRACE_SECONDS
            if sub_args[:2] == ["tf", "apply"]
            else None,
        )


# ── Global Dispatcher Singleton ───────────────────────────────────────────────

_DISPATCHER_INSTANCE: McpDispatcher | None = None
_DISPATCHER_LOCK = threading.Lock()


def get_mcp_dispatcher() -> McpDispatcher:
    """Return the installed dispatcher, else the global SubprocessDispatcher singleton."""
    global _DISPATCHER_INSTANCE
    with _DISPATCHER_LOCK:
        if _DISPATCHER_INSTANCE is None:
            _DISPATCHER_INSTANCE = SubprocessDispatcher()
        return _DISPATCHER_INSTANCE


def install_mcp_dispatcher(dispatcher: McpDispatcher) -> None:
    """Make `dispatcher` the one that every MCP tool uses, until `reset_mcp_dispatcher`."""
    global _DISPATCHER_INSTANCE
    with _DISPATCHER_LOCK:
        _DISPATCHER_INSTANCE = dispatcher


def reset_mcp_dispatcher() -> None:
    """Remove the installed dispatcher and the singleton."""
    global _DISPATCHER_INSTANCE
    with _DISPATCHER_LOCK:
        _DISPATCHER_INSTANCE = None
