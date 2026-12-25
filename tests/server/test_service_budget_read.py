"""The Service reads the shared GitHub request window when it starts, and then each minute (#11670).

The pods of the rows send the requests, and Prometheus does not scrape them. So the gauge of the
spent requests holds what the Service reads in the shared store.
"""

from __future__ import annotations

import asyncio
import logging
import threading
from collections.abc import Callable

import pytest
from fakeredis import FakeServer

from devops_cli.config.constants import (
    CONST_SERVICE_BUDGET_READ_SECONDS,
    CONST_SERVICE_METRIC_BUDGET_SPENT,
)
from devops_cli.config.settings import ServiceConfig
from devops_cli.roadmap.shared_state import RequestLimits, RequestWindows
from devops_cli.server.service import ServiceManager
from devops_cli.telemetry.metrics import GLOBAL_METRICS
from tests.support.fakes.valkey import valkey_client_on

LIMITS = RequestLimits(per_hour=500, content_per_minute=60, content_per_hour=400)
BOUND_SECONDS = 5.0


def _windows(server: FakeServer) -> RequestWindows:
    return RequestWindows(valkey_client_on(server), "42", LIMITS)


def _spent_after_each_read(server: FakeServer, *steps: Callable[[], object]) -> list[float]:
    """The gauge after the first read of a Service on `server`, and after the read that follows
    each one of `steps`."""
    spent: list[float] = []
    waiting = iter(steps)
    done = threading.Event()

    async def sleep(seconds: float) -> None:
        assert seconds == CONST_SERVICE_BUDGET_READ_SECONDS
        spent.append(GLOBAL_METRICS.get_gauge_value(CONST_SERVICE_METRIC_BUDGET_SPENT))
        step = next(waiting, None)
        if step is None:
            done.set()
            await asyncio.Event().wait()
        else:
            step()

    async def run() -> None:
        manager = ServiceManager(
            config=ServiceConfig(), jobs={}, windows=_windows(server), sleep_func=sleep
        )
        await manager.start()
        try:
            assert await asyncio.to_thread(done.wait, BOUND_SECONDS)
        finally:
            await manager.drain_and_stop()

    asyncio.run(run())
    return spent


def test_the_gauge_follows_the_requests_that_another_pod_sent() -> None:
    server = FakeServer()
    pod = _windows(server)
    for _ in range(3):
        pod.admit()

    assert _spent_after_each_read(server, pod.admit, lambda: None) == [3.0, 4.0, 4.0]


def test_a_store_that_does_not_answer_is_logged_and_read_again(
    caplog: pytest.LogCaptureFixture,
) -> None:
    server = FakeServer()
    pod = _windows(server)
    pod.admit()

    def store(*, up: bool) -> Callable[[], None]:
        def change() -> None:
            server.connected = up

        return change

    with caplog.at_level(logging.ERROR, logger="devops_cli.server.service"):
        spent = _spent_after_each_read(server, store(up=False), store(up=True), pod.admit)

    errors = [record.getMessage() for record in caplog.records if record.levelno >= logging.ERROR]
    assert spent == [1.0, 1.0, 1.0, 2.0]
    assert ["could not read the shared GitHub request window" in text for text in errors] == [True]
