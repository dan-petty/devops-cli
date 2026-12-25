"""Git calls to a remote with a low-speed limit and retries (#10637).

`git fetch` and `git ls-remote` over HTTPS wait for the TCP connect of libcurl, 300 s, and a stalled
transfer has no limit. A short outage of GitHub then held a row for 5 minutes and ended it as an
error. `run_git_network` adds the low-speed limit and a timeout to each call, tries it again twice
with a wait that doubles, and raises `GitNetworkError` when a network failure stays.
"""

from __future__ import annotations

import re
import subprocess
from collections.abc import Sequence
from pathlib import Path
from typing import Final

import tenacity

from devops_cli.core import clock
from devops_cli.core.process import run_subprocess
from devops_cli.exceptions.git import GitNetworkError
from devops_cli.git.worktree_inventory import git_message
from devops_cli.security.sanitizer import mask_secrets

# A transfer under 1000 bytes/s for 30 s ends: git passes both to libcurl.
GIT_LOW_SPEED_LIMIT_BYTES: Final[int] = 1000
GIT_LOW_SPEED_TIME_SECONDS: Final[int] = 30
# One attempt ends after 2 minutes, a bound for a connect that the low-speed limit does not cover.
GIT_NETWORK_TIMEOUT_SECONDS: Final[float] = 120.0
GIT_NETWORK_RETRIES: Final[int] = 2
GIT_NETWORK_FIRST_WAIT_SECONDS: Final[float] = 2.0

_TRANSIENT: Final[re.Pattern[str]] = re.compile(
    r"timed out|Failed to connect|Could not resolve host|Recv failure|Send failure"
    r"|Connection (reset|refused|aborted)|returned error: 5\d\d|HTTP/\S+ 5\d\d|HTTP code 5\d\d"
    r"|RPC failed|early EOF|unexpected disconnect|Operation too slow|SSL_connect|TLS (connect|handshake)",
    re.IGNORECASE,
)


def is_network_failure(text: str) -> bool:
    """Whether `text`, the error text of a git command, shows a fault of the network or a server."""
    return _TRANSIENT.search(text) is not None


class _Transient(Exception):
    """One attempt that a network failure ended."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def run_git_network(
    argv: Sequence[str],
    *,
    cwd: Path | None = None,
    operation: str = "network",
) -> subprocess.CompletedProcess[str]:
    """Run `argv`, a git command, with the low-speed limit and a timeout; try it again twice when a
    network failure ends it. A failure of any other kind comes back as the process, as
    `run_subprocess(check=False)` gives it. A network failure that stays raises `GitNetworkError`
    for `operation`, credentials masked."""
    limited = [argv[0], *_limits(), *argv[1:]]

    def attempt() -> subprocess.CompletedProcess[str]:
        try:
            proc = run_subprocess(
                limited, cwd=cwd, check=False, quiet=True, timeout=GIT_NETWORK_TIMEOUT_SECONDS
            )
        except subprocess.TimeoutExpired as exc:
            raise _Transient(f"no answer in {exc.timeout:g} s") from exc
        if proc.returncode != 0 and is_network_failure(str(proc.stderr or "")):
            raise _Transient(git_message(proc))
        return proc

    retrying = tenacity.Retrying(
        stop=tenacity.stop_after_attempt(GIT_NETWORK_RETRIES + 1),
        wait=tenacity.wait_exponential(multiplier=GIT_NETWORK_FIRST_WAIT_SECONDS, exp_base=2),
        retry=tenacity.retry_if_exception_type(_Transient),
        sleep=clock.sleep,
        reraise=True,
    )
    try:
        return retrying(attempt)
    except _Transient as exc:
        command = " ".join(argv[1:])
        raise GitNetworkError(
            mask_secrets(f"`git {command}` failed on the network: {exc.reason}"),
            operation=operation,
        ) from exc


def _limits() -> list[str]:
    return [
        "-c",
        f"http.lowSpeedLimit={GIT_LOW_SPEED_LIMIT_BYTES}",
        "-c",
        f"http.lowSpeedTime={GIT_LOW_SPEED_TIME_SECONDS}",
    ]
