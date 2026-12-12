"""The Service runs the probe of the Job creates when it starts its rows, outside the round hold,
and then every hour (#9493).

The store of the Service is a fake server, and the probe is a function that the test gives, so the
tests see when the Service calls it and what it does with a failure of it.
"""

from __future__ import annotations

import asyncio
import logging
import threading
from typing import Any

import pytest
from fakeredis import FakeServer

from devops_cli.config.constants import CONST_SERVICE_JOB_PROBE_SECONDS
from devops_cli.config.settings import GitHubAppConfig, ServiceConfig
from devops_cli.exceptions.k8s import ClusterJobError
from devops_cli.roadmap.shared_state import SharedState
from devops_cli.server.service import ServiceManager
from tests.support.fakes.valkey import valkey_client_on

REPO = "example-org/repo1"
BOUND_SECONDS = 5.0


def _config() -> ServiceConfig:
    return ServiceConfig(
        repos=[REPO],
        github_app=GitHubAppConfig(app_id=1001, installation_ids={"example-org": 42}, slug="bot"),
    )


class _Run:
    """A Service whose probe is `probe`: its sleep returns at once for the hour of the probe until
    `runs` runs of the probe, and never returns for any other wait."""

    def __init__(self, probe: Any, *, runs: int, state: SharedState | None = None) -> None:
        self.calls: list[int] = []
        self.sleeps: list[float] = []
        self._runs = runs
        self._done = threading.Event()
        self.manager = ServiceManager(
            config=_config(),
            jobs={},
            shared_state=state,
            job_probe=self._probe(probe),
            sleep_func=self._sleep,
        )

    def _probe(self, probe: Any) -> Any:
        def run() -> None:
            self.calls.append(len(self.calls) + 1)
            if len(self.calls) >= self._runs:
                self._done.set()
            probe(len(self.calls))

        return run

    async def _sleep(self, seconds: float) -> None:
        if seconds == CONST_SERVICE_JOB_PROBE_SECONDS and len(self.calls) < self._runs:
            self.sleeps.append(seconds)
            await asyncio.sleep(0)
            return
        await asyncio.Event().wait()

    async def go(self) -> None:
        await self.manager.start()
        try:
            assert await asyncio.to_thread(self._done.wait, BOUND_SECONDS)
        finally:
            await self.manager.drain_and_stop()


def test_the_probe_runs_at_the_start_and_again_after_each_hour() -> None:
    run = _Run(lambda _count: None, runs=3)

    asyncio.run(run.go())

    assert (run.calls, run.sleeps) == ([1, 2, 3], [CONST_SERVICE_JOB_PROBE_SECONDS] * 2)


def test_the_probe_runs_while_the_round_hold_fails_closed_and_reads_no_hold() -> None:
    """The store is down, so each round fails closed. The probe reads no hold and still runs."""
    server = FakeServer(server_type="valkey")
    state = SharedState(valkey_client_on(server), "42")
    assert state.write_sentinel()
    holds: list[int] = []
    read = state.round_hold

    def counted() -> str | None:
        holds.append(1)
        return read()

    state.round_hold = counted  # type: ignore[method-assign]
    server.connected = False
    run = _Run(lambda _count: None, runs=1, state=state)

    asyncio.run(run.go())

    assert (run.calls, holds) == ([1], [])


def test_a_probe_that_fails_is_logged_at_error_and_the_next_hour_runs_it_again(
    caplog: pytest.LogCaptureFixture,
) -> None:
    def fail_first(count: int) -> None:
        if count == 1:
            raise ClusterJobError("The Kubernetes API refused to read CronJob")

    run = _Run(fail_first, runs=2)

    with caplog.at_level(logging.ERROR, logger="devops_cli.server.service"):
        asyncio.run(run.go())

    errors = [record.getMessage() for record in caplog.records if record.levelno >= logging.ERROR]
    assert (run.calls, [message for message in errors if "refused to read CronJob" in message]) == (
        [1, 2],
        errors,
    )
    assert len(errors) == 1


def test_an_unexpected_error_in_a_round_is_logged_with_its_trace_and_the_next_round_runs(
    caplog: pytest.LogCaptureFixture,
) -> None:
    def fail_first(count: int) -> None:
        if count == 1:
            raise KeyError("activeDeadlineSeconds")

    run = _Run(fail_first, runs=2)

    with caplog.at_level(logging.ERROR, logger="devops_cli.server.service"):
        asyncio.run(run.go())

    errors = [record for record in caplog.records if record.levelno >= logging.ERROR]
    assert (run.calls, len(errors), "KeyError" in errors[0].getMessage()) == ([1, 2], 1, True)
    assert errors[0].exc_info is not None
    assert run.manager.job_probe_task is not None


def test_a_service_with_no_probe_starts_no_task() -> None:
    manager = ServiceManager(config=_config(), jobs={})

    async def start() -> None:
        await manager.start()
        await manager.drain_and_stop()

    asyncio.run(start())

    assert manager.job_probe_task is None
