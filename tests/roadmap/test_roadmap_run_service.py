"""The service that `devops roadmap run` feeds: its lanes, its halt and budget files, and its MCP
mirror (#981).
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from devops_cli.ai.mcp.server import roadmap_run
from devops_cli.github.app_installation import required_installation_permissions
from devops_cli.server.service import no_round_pause
from tests.support.fakes.github import GitHubApiFake, github_json
from tests.support.fakes.mcp_dispatcher import DispatcherFake
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.roadmap_run import PLACED, REPO

pytestmark = pytest.mark.usefixtures("keyring_store")


def _generate_app_pem() -> str:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()


_TEST_APP_PEM = _generate_app_pem()


@pytest.fixture
def service_settings(monkeypatch: pytest.MonkeyPatch, github_api: GitHubApiFake) -> None:
    """The settings `devops serve --service` needs to manage REPO as a GitHub App."""
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_REPOS", f'["{REPO}"]')
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_GITHUB_APP_APP_ID", "1001")
    owner = REPO.partition("/")[0]
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_GITHUB_APP_INSTALLATION_IDS", json.dumps({owner: 42}))
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_GITHUB_APP_SLUG", "devops-roadmap")
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY", _TEST_APP_PEM)
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_GITHUB_APP_WEBHOOK_SECRET", "secret-1")
    github_api.route(
        "GET",
        "/app/installations/42",
        github_json({"permissions": required_installation_permissions()}),
    )


@pytest.mark.usefixtures("service_settings")
def test_service_wiring(cli: Callable[..., Any], server_starter: Any) -> None:
    """`devops serve --service` starts the stateless webhook router with no lane jobs or Lease (#4574)."""
    res = cli(["serve", "--service"])
    fastapi_app = server_starter.apps[0]

    assert (
        res.exit_code,
        list(fastapi_app.state.jobs),
        fastapi_app.state.pause_until is no_round_pause,
        fastapi_app.state.service_manager.rows_lease is None,
    ) == (
        0,
        ["default"],
        True,
        True,
    )


def test_mcp_mirror_roadmap_run(
    seeded_store: InMemoryRoadmapStore, mcp_dispatcher: DispatcherFake
) -> None:
    """FastMCP roadmap_run returns the reply of the command and hands it `--repo`."""
    seeded_store.seed_issue("An item", fields=PLACED)
    mcp_dispatcher.answer("no item is due")

    due = roadmap_run(repo=REPO)

    assert (due, mcp_dispatcher.last.sub_args) == (
        "no item is due",
        ("roadmap", "run", "--repo", REPO),
    )


def test_the_roadmap_run_command_mutates_nothing_and_calls_no_stub(
    seeded_store: InMemoryRoadmapStore, cli: Callable[..., Any]
) -> None:
    """`devops roadmap run` returns the due tuple, mutates nothing, and calls no stub."""
    seeded_store.seed_issue("An item", fields=PLACED)
    items_before = [it.model_dump() for it in seeded_store.items()]
    writes_before = seeded_store.job_writes()

    res = cli("roadmap", "run", "--repo", REPO)

    assert (
        res.exit_code,
        [it.model_dump() for it in seeded_store.items()] == items_before,
        seeded_store.job_writes() == writes_before,
    ) == (0, True, True)
