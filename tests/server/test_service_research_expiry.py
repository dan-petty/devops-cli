"""The Service deletes the expired pages of the research index when it starts its rows, and then
once a day (#11227).

The pages are in the in-memory Qdrant, and the delete is the function that `devops serve --service`
gives to the Service, so the tests read what stays in the collection.
"""

from __future__ import annotations

import asyncio
import logging
import threading
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from devops_cli.ai.page_text import PageText
from devops_cli.ai.research.store import ResearchStore, expire_research_pages
from devops_cli.config.constants import (
    CONST_SERVICE_JOB_PROBE_SECONDS,
    CONST_SERVICE_RESEARCH_EXPIRY_SECONDS,
)
from devops_cli.config.settings import GitHubAppConfig, ServiceConfig
from devops_cli.server.service import ServiceManager
from tests.support.fakes.github import GitHubApiFake, github_json

pytestmark = pytest.mark.usefixtures("keyring_store")

LIVE_URL = "https://example.com/live"
EXPIRED_URL = "https://example.com/expired"
BOUND_SECONDS = 5.0


def _store_one_expired_and_one_live_page(qdrant: Any, embedder: Any) -> ResearchStore:
    store = ResearchStore(qdrant, embedder)
    now = datetime.now(UTC)
    for url, age in ((EXPIRED_URL, store.expiry_days + 1), (LIVE_URL, 1)):
        fetched_at = now - timedelta(days=age)
        page = PageText(
            source_url=url, text=f"Text of {url}", fetched_at=fetched_at, truncated=False
        )
        store.upsert(page, "Which pages stay?")
    return store


def _urls(qdrant: Any, store: ResearchStore) -> list[str]:
    return [point["payload"]["source_url"] for point in qdrant.collections[store.collection_name]]


class _Run:
    """A Service that runs `expire` until it ran `runs` times and the probe of the Job creates ran
    `runs` times: its sleep returns at once for the wait of each, and never for another wait."""

    def __init__(self, expire: Callable[[], object], *, runs: int) -> None:
        self.expiries = 0
        self.probes = 0
        self.expiry_sleeps = 0
        self.probe_sleeps = 0
        self.sleeps: list[float] = []
        self._expire = expire
        self._runs = runs
        self._done = threading.Event()
        self.manager = ServiceManager(
            config=ServiceConfig(
                repos=["example-org/repo1"],
                github_app=GitHubAppConfig(
                    app_id=1001, installation_ids={"example-org": 42}, slug="bot"
                ),
            ),
            job_probe=self._count_probe,
            research_expiry=self._count_expiry,
            sleep_func=self._sleep,
        )

    def _count_probe(self) -> None:
        self.probes += 1

    def _count_expiry(self) -> None:
        self.expiries += 1
        self._expire()

    async def _sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        if seconds == CONST_SERVICE_RESEARCH_EXPIRY_SECONDS:
            self.expiry_sleeps += 1
            runs_again = self.expiries < self._runs
        elif seconds == CONST_SERVICE_JOB_PROBE_SECONDS:
            self.probe_sleeps += 1
            runs_again = self.probes < self._runs
        else:
            runs_again = False
        # A step logs its error before its sleep, so the stop waits for both final sleeps.
        if self.expiry_sleeps >= self._runs and self.probe_sleeps >= self._runs:
            self._done.set()
        if runs_again:
            await asyncio.sleep(0)
            return
        await asyncio.Event().wait()

    async def go(self) -> None:
        await self.manager.start()
        try:
            assert await asyncio.to_thread(self._done.wait, BOUND_SECONDS)
        finally:
            await self.manager.drain_and_stop()


def test_the_service_deletes_an_expired_page_and_keeps_a_live_page(
    qdrant: Any, embedder: Any
) -> None:
    store = _store_one_expired_and_one_live_page(qdrant, embedder)

    asyncio.run(_Run(expire_research_pages, runs=1).go())

    assert _urls(qdrant, store) == [LIVE_URL]


def test_the_service_deletes_again_after_each_day() -> None:
    run = _Run(lambda: None, runs=3)

    asyncio.run(run.go())

    assert (run.expiries, run.sleeps.count(CONST_SERVICE_RESEARCH_EXPIRY_SECONDS)) == (3, 3)


def test_an_unavailable_qdrant_is_logged_at_error_and_stops_no_other_work(
    qdrant: Any, embedder: Any, caplog: pytest.LogCaptureFixture
) -> None:
    """The probe of the Job creates goes on, and the delete runs again the next day."""
    store = _store_one_expired_and_one_live_page(qdrant, embedder)
    qdrant.refusing = True
    run = _Run(expire_research_pages, runs=2)

    with caplog.at_level(logging.ERROR, logger="devops_cli.server.service"):
        asyncio.run(run.go())

    errors = [record for record in caplog.records if record.levelno >= logging.ERROR]
    assert (run.probes, run.expiries) == (2, 2)
    assert ["Server is unreachable" in record.getMessage() for record in errors] == [True, True]
    assert all(record.exc_info is not None for record in errors)
    assert _urls(qdrant, store) == [EXPIRED_URL, LIVE_URL]


def test_a_cluster_with_no_research_collection_gets_no_delete_and_no_new_collection(
    qdrant: Any, embedder: Any
) -> None:
    """The token of the Service cannot create the collection (#4015)."""
    expire_research_pages()

    assert [name for name, *_ in qdrant.calls if name != "get_collection_info"] == []
    assert qdrant.collections == {}


def test_a_service_with_no_research_expiry_starts_no_task() -> None:
    manager = ServiceManager(config=ServiceConfig())

    async def start() -> None:
        await manager.start()
        await manager.drain_and_stop()

    asyncio.run(start())

    assert manager.periodic_tasks == []


@pytest.fixture(scope="module")
def app_pem() -> str:
    """A private RSA PEM for the App JWT of the start check."""
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()


@pytest.mark.parametrize(
    ("url", "preview", "given"),
    [
        pytest.param("http://localhost:6333", "false", expire_research_pages, id="qdrant"),
        pytest.param("", "false", None, id="no-qdrant-url"),
        pytest.param("http://localhost:6333", "true", None, id="preview"),
    ],
)
def test_serve_service_gives_the_delete_to_a_service_with_a_qdrant(
    cli: Callable[..., Any],
    github_api: GitHubApiFake,
    server_starter: Any,
    monkeypatch: pytest.MonkeyPatch,
    isolate_devops_cli_config: Path,
    app_pem: str,
    url: str,
    preview: str,
    given: Callable[[], None] | None,
) -> None:
    from devops_cli.github.app_installation import required_installation_permissions

    config = isolate_devops_cli_config.read_text(encoding="utf-8")
    isolate_devops_cli_config.write_text(
        config.replace("qdrant:\n  url: http://localhost:6333\n", f"qdrant:\n  url: {url}\n"),
        encoding="utf-8",
    )
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_PREVIEW", preview)
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_REPOS", '["example-org/repo1"]')
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_GITHUB_APP_APP_ID", "1001")
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_GITHUB_APP_INSTALLATION_IDS", '{"example-org": 42}')
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_GITHUB_APP_SLUG", "devops-roadmap")
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY", app_pem)
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_GITHUB_APP_WEBHOOK_SECRET", "secret-1")
    github_api.route(
        "GET",
        "/app/installations/42",
        github_json({"permissions": required_installation_permissions()}),
    )

    result = cli(["serve", "--service"])

    assert result.exit_code == 0, result.output
    (call,) = server_starter.calls
    assert call.target.keywords["research_expiry"] is given
