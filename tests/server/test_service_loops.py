"""Tests for Service poll loop and rows Lease error logging and retry guards (#9602)."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from typing import Any

import pytest

from devops_cli.config.constants import CONST_SERVICE_ROWS_LEASE_NAME
from devops_cli.config.settings import GitHubAppConfig, ServiceConfig
from devops_cli.exceptions.base import DevOpsCLIError
from devops_cli.k8s.lease import LeaseTiming
from devops_cli.lang import MESSAGES
from devops_cli.server.service import ServiceManager


def _config() -> ServiceConfig:
    return ServiceConfig(
        repos=["example-org/repo1"],
        github_app=GitHubAppConfig(app_id=1001, installation_ids={"example-org": 42}, slug="bot"),
    )


class _ServiceWithFakePoll(ServiceManager):
    def __init__(self, fake_poll: Callable[[int, ServiceManager], None], **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.calls: list[int] = []
        self._fake_poll = fake_poll

    def _poll(self) -> None:
        self.calls.append(len(self.calls) + 1)
        self._fake_poll(len(self.calls), self)


class _FakeLease:
    def __init__(self, *, keep_returns_immediately: bool = False) -> None:
        self.name = CONST_SERVICE_ROWS_LEASE_NAME
        self.timing = LeaseTiming()
        self.keep_started = False
        self.keep_done = False
        self._release_keep = asyncio.Event()
        self._keep_returns_immediately = keep_returns_immediately

    async def acquire(self) -> None:
        return None

    async def keep(self) -> None:
        self.keep_started = True
        try:
            if not self._keep_returns_immediately:
                await self._release_keep.wait()
        finally:
            self.keep_done = True

    def stop_keep(self) -> None:
        self._release_keep.set()


def test_a_poll_that_raises_is_logged_at_error_and_the_next_poll_runs(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """An unexpected error in `_poll` is logged at ERROR with traceback and polling continues."""
    sleeps: list[float] = []

    async def _sleep(seconds: float) -> None:
        sleeps.append(seconds)

    def _fake_poll(count: int, mgr: ServiceManager) -> None:
        if count == 1:
            raise KeyError("pause")
        mgr._stop_event.set()

    manager = _ServiceWithFakePoll(_fake_poll, config=_config(), jobs={}, sleep_func=_sleep)

    with caplog.at_level(logging.ERROR, logger="devops_cli.server.service"):
        asyncio.run(asyncio.wait_for(manager._tick_loop(), timeout=5))

    errors = [rec for rec in caplog.records if rec.levelno >= logging.ERROR]
    assert manager.calls == [1, 2]
    assert len(errors) == 1
    assert errors[0].exc_info is not None
    assert "KeyError" in errors[0].getMessage()
    assert sleeps == [manager.poll_interval(), manager.poll_interval()]


def test_a_stop_that_is_set_before_the_start_polls_nothing(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """When `_stop_event` is set before `_tick_loop` starts, no poll runs and nothing is logged."""
    sleeps: list[float] = []

    async def _sleep(seconds: float) -> None:
        sleeps.append(seconds)

    manager = _ServiceWithFakePoll(
        lambda _count, _mgr: None, config=_config(), jobs={}, sleep_func=_sleep
    )
    manager._stop_event.set()

    with caplog.at_level(logging.ERROR, logger="devops_cli.server.service"):
        asyncio.run(asyncio.wait_for(manager._tick_loop(), timeout=5))

    assert manager.calls == []
    assert [rec for rec in caplog.records if rec.levelno >= logging.ERROR] == []


def test_a_read_of_the_rows_state_that_raises_is_logged_and_read_again(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A non-DevOpsCLIError during `_read_state` logs at ERROR with traceback and retries."""
    lease = _FakeLease()
    waits: list[float] = []
    calls: list[int] = []

    async def _sleep(seconds: float) -> None:
        waits.append(seconds)

    manager = ServiceManager(config=_config(), jobs={}, sleep_func=_sleep)

    def _fake_read_state() -> None:
        calls.append(len(calls) + 1)
        if len(calls) == 1:
            raise RuntimeError("the volume answered with no file")
        manager._stop_event.set()

    manager._read_state = _fake_read_state  # type: ignore[method-assign]

    with caplog.at_level(logging.ERROR, logger="devops_cli.server.service"):
        try:
            asyncio.run(asyncio.wait_for(manager._hold_rows(lease), timeout=5))  # type: ignore[arg-type]
        finally:
            lease.stop_keep()

    errors = [rec for rec in caplog.records if rec.levelno >= logging.ERROR]
    assert calls == [1, 2]
    assert len(errors) == 1
    assert errors[0].exc_info is not None
    assert "RuntimeError" in errors[0].getMessage()
    assert waits == [lease.timing.retry]
    assert manager._rows_started is False


def test_the_lease_is_kept_while_the_read_is_tried_again() -> None:
    """`lease.keep()` starts before `_read_state` and stays active across read retries."""
    lease = _FakeLease()
    observed: list[tuple[bool, bool]] = []
    calls = 0

    async def _sleep(_seconds: float) -> None:
        await asyncio.sleep(0)

    manager = ServiceManager(config=_config(), jobs={}, sleep_func=_sleep)

    def _fake_read_state() -> None:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RuntimeError("transient read error")
        observed.append((lease.keep_started, not lease.keep_done))
        manager._stop_event.set()

    manager._read_state = _fake_read_state  # type: ignore[method-assign]

    try:
        asyncio.run(asyncio.wait_for(manager._hold_rows(lease), timeout=5))  # type: ignore[arg-type]
    finally:
        lease.stop_keep()

    assert observed == [(True, True)]


def test_a_loss_of_the_lease_during_the_read_starts_no_row(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """When `lease.keep()` ends during read retries, rows never start and `/healthz` fails."""
    lease = _FakeLease(keep_returns_immediately=True)

    async def _sleep(_seconds: float) -> None:
        await asyncio.sleep(0)

    manager = ServiceManager(
        config=_config(),
        jobs={},
        rows_lease=lease,  # type: ignore[arg-type]
        sleep_func=_sleep,
    )

    def _always_fail() -> None:
        raise RuntimeError("disk offline")

    manager._read_state = _always_fail  # type: ignore[method-assign]

    async def _run() -> None:
        await manager.start()
        assert manager._rows_task is not None
        await asyncio.wait_for(manager._rows_task, timeout=5)

    with caplog.at_level(logging.ERROR, logger="devops_cli.server.service"):
        asyncio.run(_run())

    assert manager._rows_started is False
    expected = MESSAGES.serve.rows_lease_lost.format(lease=lease.name, seconds="10")
    assert any(rec.getMessage() == expected for rec in caplog.records)
    assert manager.is_healthy() is False


def test_a_devops_cli_error_of_the_read_is_logged_once_and_starts_no_row(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A `DevOpsCLIError` during `_read_state` logs `rows_start_failed` once and stops without retry."""
    lease = _FakeLease()
    calls = 0

    async def _sleep(_seconds: float) -> None:
        await asyncio.sleep(0)

    manager = ServiceManager(config=_config(), jobs={}, sleep_func=_sleep)

    def _raise_cli_error() -> None:
        nonlocal calls
        calls += 1
        raise DevOpsCLIError("the ledger could not be read")

    manager._read_state = _raise_cli_error  # type: ignore[method-assign]

    with caplog.at_level(logging.ERROR, logger="devops_cli.server.service"):
        try:
            asyncio.run(asyncio.wait_for(manager._hold_rows(lease), timeout=5))  # type: ignore[arg-type]
        finally:
            lease.stop_keep()

    errors = [rec for rec in caplog.records if rec.levelno >= logging.ERROR]
    assert calls == 1
    assert len(errors) == 1
    assert errors[0].exc_info is not None
    assert errors[0].getMessage() == MESSAGES.serve.rows_start_failed.format(
        lease=lease.name,
        kind="DevOpsCLIError",
        error="the ledger could not be read",
    )
    assert manager._rows_started is False
