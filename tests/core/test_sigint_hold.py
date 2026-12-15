"""Tests for `SigintHold` signal-disposition preservation (#10004)."""

from __future__ import annotations

import signal
import subprocess
from typing import Any

import pytest

from devops_cli.core.process import run_subprocess
from devops_cli.core.sigint_hold import SigintHold
from tests.support.fakes.process import popen_answering


def test_sigint_hold_preserves_sig_ign_for_parent_and_children(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When SIGINT is already `SIG_IGN`, `SigintHold.start()` leaves `SIG_IGN` in place so a
    child spawned inside `run_subprocess` inherits `SIG_IGN` across exec (#10004)."""
    observed_in_popen: list[Any] = []

    def _capture_sigint(args: Any, **_call: Any) -> subprocess.CompletedProcess[str]:
        observed_in_popen.append(signal.getsignal(signal.SIGINT))
        return subprocess.CompletedProcess(args, 0, "ok\n", "")

    monkeypatch.setattr(subprocess, "Popen", popen_answering(_capture_sigint))
    previous = signal.signal(signal.SIGINT, signal.SIG_IGN)
    try:
        hold = SigintHold.start()
        try:
            assert signal.getsignal(signal.SIGINT) == signal.SIG_IGN
            run_subprocess(["demo-cmd"], capture_output=True, text=True, check=True, quiet=True)
        finally:
            hold.release()
        assert signal.getsignal(signal.SIGINT) == signal.SIG_IGN
    finally:
        signal.signal(signal.SIGINT, previous)

    assert observed_in_popen == [signal.SIG_IGN]
