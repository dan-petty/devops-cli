"""The metrics server of the Service, which serves its counters while the Service stops (#4876).

uvicorn closes its socket on SIGTERM, before the drain, so its `/metrics` route answers no scrape
while the rounds of the drain count. `create_service_app(metrics_port=...)` starts a
prometheus-client server on a port of its own, which serves `GLOBAL_METRICS` until the process
exits, and the stop waits one scrape interval after the drain. The tests give the app an in-memory
starter through `start_metrics`, so only the contract test of the real starter binds a port, a
loopback port that the test process owns.
"""

from __future__ import annotations

import asyncio
import functools
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx2
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from prometheus_client import CollectorRegistry, ProcessCollector

from devops_cli.config.constants import (
    CONST_SERVICE_STOP_CUT_SECONDS,
    CONST_SERVICE_STOP_DRAIN_SECONDS,
    CONST_SERVICE_STOP_GRACE_SECONDS,
    CONST_SERVICE_STOP_SCRAPE_WAIT_SECONDS,
)
from devops_cli.config.settings import GitHubAppConfig, ServiceConfig, Settings
from devops_cli.server import service
from devops_cli.server.service import create_service_app, start_metrics_server
from devops_cli.telemetry.metrics import GLOBAL_METRICS

REPO = "example-org/repo1"
METRICS_PORT = 8001


@pytest.fixture(autouse=True)
def _reset_metrics() -> Iterator[None]:
    """Start and end each test with no recorded metric."""
    GLOBAL_METRICS.reset()
    yield
    GLOBAL_METRICS.reset()


def _settings() -> Settings:
    """The settings of a Service with one repository."""
    return Settings(
        service=ServiceConfig(
            repos=[REPO],
            github_app=GitHubAppConfig(
                app_id=1001, installation_ids={"example-org": 42}, slug="bot-account"
            ),
        )
    )


class FakeMetricsServer:
    """The server that a fake start gives back: it records a stop."""

    def __init__(self) -> None:
        self.stopped = False

    def shutdown(self) -> None:
        """Record the stop."""
        self.stopped = True


class FakeMetricsStart:
    """An in-memory `start_metrics`: it records the host, the port and the registry of each start."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, int, CollectorRegistry]] = []
        self.server = FakeMetricsServer()

    def __call__(self, host: str, port: int, registry: CollectorRegistry) -> FakeMetricsServer:
        self.calls.append((host, port, registry))
        return self.server


class StopSleep:
    """The sleep of the Service. The poll loop waits in it until the stop cancels the loop. A sleep
    of the stop returns at once and records its seconds, whether a worker thread still runs, and
    whether the metrics server was stopped."""

    def __init__(self, metrics: FakeMetricsStart) -> None:
        self.app: FastAPI | None = None
        self.metrics = metrics
        self.waits: list[tuple[float, bool, bool]] = []

    async def __call__(self, seconds: float) -> None:
        assert self.app is not None
        manager = self.app.state.service_manager
        if not manager.is_draining():
            await asyncio.Event().wait()
        workers_alive = any(worker.is_alive() for worker in manager.workers.values())
        self.waits.append((seconds, workers_alive, self.metrics.server.stopped))


def _service_app(metrics: FakeMetricsStart, **options: Any) -> tuple[FastAPI, StopSleep]:
    """A Service app with the fake start and the stop sleep, and that sleep."""
    sleep = StopSleep(metrics)
    app = create_service_app(
        settings=_settings(),
        webhook_secret="secret-1",
        sleep_func=sleep,
        start_metrics=metrics,
        **options,
    )
    sleep.app = app
    return app, sleep


@pytest.fixture(autouse=True)
def fake_proc_tree(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point the process collector of the real metrics server at a small tree in the run's
    temporary directory, because the host path guard fails a read of the host `/proc` (#9227).
    `proc` is the argument of prometheus-client that names the root of that tree."""
    proc = tmp_path / "proc"
    (proc / "self" / "fd").mkdir(parents=True)
    (proc / "self" / "fd" / "0").write_text("", encoding="utf-8")
    (proc / "stat").write_text("btime 1700000000\n", encoding="utf-8")
    fields = " ".join(["1"] * 23)
    (proc / "self" / "stat").write_text(f"1 (python) {fields}\n", encoding="utf-8")
    (proc / "self" / "limits").write_text(
        "Max open files            1024                 1024                 files\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(
        service, "ProcessCollector", functools.partial(ProcessCollector, proc=str(proc))
    )
    return proc


def test_the_service_serves_its_registry_on_the_metrics_port() -> None:
    """The start of the Service starts the metrics server on the host and the port that it gets,
    with the registry of `GLOBAL_METRICS`, which holds the counters of the Service."""
    metrics = FakeMetricsStart()
    app, _ = _service_app(metrics, metrics_host="127.0.0.1", metrics_port=METRICS_PORT)

    with TestClient(app):
        started = list(metrics.calls)

    assert started == [("127.0.0.1", METRICS_PORT, GLOBAL_METRICS.registry)]


def test_with_no_metrics_port_the_service_starts_no_metrics_server_and_does_not_wait() -> None:
    """With no metrics port, the Service starts no metrics server and its stop has no scrape
    wait, so the default app binds no second port."""
    metrics = FakeMetricsStart()
    app, sleep = _service_app(metrics)

    with TestClient(app):
        pass

    assert (metrics.calls, sleep.waits) == ([], [])


def test_the_stop_waits_one_scrape_interval_after_the_drain_with_the_metrics_server_up() -> None:
    """After the drain, the stop sleeps one scrape interval. No worker thread runs then, and the
    metrics server still runs through the wait and after it, until the process exits."""
    metrics = FakeMetricsStart()
    app, sleep = _service_app(metrics, metrics_host="127.0.0.1", metrics_port=METRICS_PORT)

    with TestClient(app):
        pass

    assert (sleep.waits, metrics.server.stopped) == (
        [(CONST_SERVICE_STOP_SCRAPE_WAIT_SECONDS, False, False)],
        False,
    )


def test_the_grace_period_covers_the_drain_the_cut_and_the_scrape_wait() -> None:
    """The grace period of the Service pod is longer than the two waits of the drain and the wait
    for the last scrape together."""
    waits = (
        CONST_SERVICE_STOP_DRAIN_SECONDS
        + CONST_SERVICE_STOP_CUT_SECONDS
        + CONST_SERVICE_STOP_SCRAPE_WAIT_SECONDS
    )

    assert CONST_SERVICE_STOP_GRACE_SECONDS > waits


def test_the_real_start_serves_the_registry_on_a_loopback_port() -> None:
    """The real `start_metrics_server` serves the registry that it gets on its own port, from a
    thread of its own. Port 0 lets the kernel choose a free loopback port, which the test process
    binds, so the network floor lets the scrape through."""
    GLOBAL_METRICS.increment_counter("devops_cli_service_metrics_server_probe_total")
    server = start_metrics_server("127.0.0.1", 0, GLOBAL_METRICS.registry)
    try:
        with httpx2.Client(trust_env=False) as client:
            response = client.get(f"http://127.0.0.1:{server.server_port}/metrics")
    finally:
        server.shutdown()
        server.server_close()

    assert (
        response.status_code,
        "devops_cli_service_metrics_server_probe_total 1.0" in response.text,
    ) == (200, True)


def test_the_real_start_serves_the_process_gc_and_platform_series() -> None:
    """The scrape of the real `start_metrics_server` holds the open file descriptors, the garbage
    collector counts and `python_info`, which the private registry does not get from the default
    registry of prometheus-client (#9227)."""
    registry = CollectorRegistry()
    server = start_metrics_server("127.0.0.1", 0, registry)
    try:
        with httpx2.Client(trust_env=False) as client:
            response = client.get(f"http://127.0.0.1:{server.server_port}/metrics")
    finally:
        server.shutdown()
        server.server_close()

    names = ("process_open_fds", "python_gc_collections_total", "python_info")
    assert (response.status_code, [name in response.text for name in names]) == (
        200,
        [True, True, True],
    )
