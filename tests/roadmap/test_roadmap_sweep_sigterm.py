"""A SIGTERM while a sweep holds the lock releases the lock and ends the sweep with status 143
(#11404).

The tests raise a real SIGTERM in the test process only after they see the handler of
`sigterm_raises`, so a defect fails the test and does not end the worker.
"""

from __future__ import annotations

import signal
from unittest.mock import MagicMock

import pytest

from devops_cli.roadmap.attempt_kill import AttemptKilled
from devops_cli.roadmap.sweep import acquire_sweep_lock
from tests.support.paths import REPO_ROOT


def test_a_sigterm_while_the_lock_is_held_releases_the_lock() -> None:
    lock = MagicMock()
    lock.acquire.return_value = True
    client = MagicMock()
    client.lock.return_value = lock
    before = signal.getsignal(signal.SIGTERM)

    with (
        pytest.raises(AttemptKilled) as killed,
        acquire_sweep_lock("example/app", client=client) as acquired,
    ):
        assert acquired is True
        assert signal.getsignal(signal.SIGTERM) not in (before, signal.SIG_DFL, None)
        signal.raise_signal(signal.SIGTERM)

    assert (killed.value.exit_status, lock.release.call_count) == (143, 1)


def test_the_lock_is_released_on_a_normal_exit_and_on_another_error() -> None:
    lock = MagicMock()
    lock.acquire.return_value = True
    client = MagicMock()
    client.lock.return_value = lock

    with acquire_sweep_lock("example/app", client=client) as acquired:
        assert acquired is True
    assert lock.release.call_count == 1

    lock.release.reset_mock()
    with (
        pytest.raises(RuntimeError, match="a fault of the row"),
        acquire_sweep_lock("example/app", client=client) as acquired,
    ):
        assert acquired is True
        raise RuntimeError("a fault of the row")
    assert lock.release.call_count == 1


def test_the_sweep_uses_sigterm_raises_and_no_other_handler() -> None:
    sweep_source = (REPO_ROOT / "src" / "devops_cli" / "roadmap" / "sweep.py").read_text(
        encoding="utf-8"
    )
    jobs_source = (REPO_ROOT / "src" / "devops_cli" / "commands" / "roadmap_jobs.py").read_text(
        encoding="utf-8"
    )

    assert "from devops_cli.roadmap.attempt_kill import" in sweep_source
    assert "sigterm_raises" in sweep_source
    assert "signal.signal" not in sweep_source
    assert "signal.signal" not in jobs_source
