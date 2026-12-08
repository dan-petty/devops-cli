"""Readers of the `kubectl` calls that `ProcessFake` records, so a test names a call by its verb and
its flags and not by the position of its words."""

from __future__ import annotations

import itertools
import signal
import subprocess
from collections.abc import Sequence
from typing import Any

from tests.support.fakes.process import ProcessFake

_FORWARD_PIDS = itertools.count(4_194_304)


class RunningForward:
    """The `kubectl port-forward` child while it runs. Each instance holds a unique fake pid >= PID_MAX_LIMIT."""

    def __init__(self, *, hang_on_wait: bool = False) -> None:
        self.pid: int = next(_FORWARD_PIDS)
        self.signals: list[int] = []
        self.waits: list[float | None] = []
        self.calls: list[tuple[str, Any]] = []
        self._hang_on_wait = hang_on_wait
        self.returncode: int | None = None

    def poll(self) -> int | None:
        return self.returncode

    def send_signal(self, sig: int) -> None:
        self.signals.append(sig)
        if sig == signal.SIGKILL or not self._hang_on_wait:
            self.returncode = -sig

    def terminate(self) -> None:
        self.calls.append(("terminate", None))
        self.send_signal(signal.SIGTERM)

    def wait(self, timeout: float | None = None) -> int:
        self.calls.append(("wait", timeout))
        self.waits.append(timeout)
        if self._hang_on_wait and self.returncode is None:
            raise subprocess.TimeoutExpired(cmd=["kubectl", "port-forward"], timeout=timeout or 0.0)
        if self.returncode is None:
            self.returncode = 0
        return self.returncode

    def kill(self) -> None:
        self.calls.append(("kill", None))
        self.send_signal(signal.SIGKILL)


def without_context(argv: Sequence[str]) -> list[str]:
    """`argv` without its `--context` flag and the value of the flag."""
    kept: list[str] = []
    skip = False
    for word in argv:
        if skip:
            skip = False
        elif word == "--context":
            skip = True
        elif not word.startswith("--context="):
            kept.append(word)
    return kept


def kubectl_calls(fake: ProcessFake) -> list[tuple[str, ...]]:
    """The argv of each `kubectl` call that `fake` recorded, in order."""
    return [call.argv for call in fake.calls if call.argv[:1] == ("kubectl",)]


def verb(argv: Sequence[str]) -> str:
    """The first word of a `kubectl` call that is no flag: `run`, `exec`, `delete`..."""
    return next(word for word in without_context(argv)[1:] if not word.startswith("-"))


def flag(argv: Sequence[str], name: str) -> str:
    """The value of the flag `name`, written `name value` or `name=value`."""
    words = list(argv)
    for position, word in enumerate(words):
        if word == name:
            return words[position + 1]
        if word.startswith(f"{name}="):
            return word[len(name) + 1 :]
    raise AssertionError(f"{name} is not in {words}")


def context_of(argv: Sequence[str]) -> str | None:
    """The kubeconfig context that `argv` names, or None."""
    try:
        return flag(argv, "--context")
    except AssertionError:
        return None


def namespace_of(argv: Sequence[str]) -> str:
    """The namespace of a call, from `-n` or `--namespace`."""
    for name in ("-n", "--namespace"):
        try:
            return flag(argv, name)
        except AssertionError:
            continue
    raise AssertionError(f"no namespace in {list(argv)}")


def after_separator(argv: Sequence[str]) -> list[str]:
    """The words after the first `--`: the command that runs in the pod."""
    words = list(argv)
    return words[words.index("--") + 1 :]
