"""The service that `devops roadmap run` feeds: its lanes, its halt and budget files, and its MCP
mirror (#981).
"""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from devops_cli.ai.mcp.server import roadmap_run
from devops_cli.config.constants import (
    CONST_SERVICE_BUDGET_FILENAME,
    CONST_SERVICE_HALT_FILENAME,
)
from devops_cli.github.app_installation import required_installation_permissions
from devops_cli.roadmap.run import (
    DEFAULT_DUE_TABLE,
    service_state_dir,
)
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
    """`devops serve --service` passes one job for each row to create_service_app, with no
    reader of a round pause: no roadmap read has a budget refusal that names one (ADR 0042).
    The app holds one `LaneSpec` for each job: the rows of the lane and its own clone
    `lanes/<lane>` (#1532, #5553, #3885). The start removes the clone of an earlier lane."""
    retired = service_state_dir() / REPO / "model-clone"
    retired.mkdir(parents=True)
    res = cli(["serve", "--service"])
    fastapi_app = server_starter.apps[0]

    assert (
        res.exit_code,
        list(fastapi_app.state.jobs),
        fastapi_app.state.pause_until is no_round_pause,
        list(fastapi_app.state.lanes),
        [(spec.name, spec.table, spec.clone_dirname) for spec in fastapi_app.state.lanes.values()],
        retired.exists(),
    ) == (
        0,
        [
            "recover",
            "metrics",
            "implement",
            "watch",
            "retitle",
            "stage",
            "cleanup",
            "open",
            "release_comments",
            "redeliver",
            "onboard",
            "incident",
            "inherit",
            "github_status",
            "cloudflare_status",
            "intake",
            "refine",
            "alternatives",
            "split",
        ],
        True,
        [row.name for row in DEFAULT_DUE_TABLE],
        [(row.name, (row,), f"lanes/{row.name}") for row in DEFAULT_DUE_TABLE],
        False,
    )


@pytest.mark.usefixtures("service_settings")
def test_the_service_that_serve_starts_reads_its_halt_and_budget_from_the_volume(
    cli: Callable[..., Any], server_starter: Any
) -> None:
    """`devops serve --service` gives the Service the state directory on its volume. A Service
    that starts there after a halt and after 60 requests in the budget window is still halted,
    and its budget still counts the 60 requests (#2474, #2523)."""
    volume = service_state_dir()
    volume.mkdir(parents=True)
    halt = {"identity": "devops-roadmap[bot]", "repo": REPO, "kind": "GitHubUnauthenticatedError"}
    (volume / CONST_SERVICE_HALT_FILENAME).write_text(json.dumps(halt), encoding="utf-8")
    window = [[(datetime.now(UTC) - timedelta(minutes=5)).isoformat(), 60]]
    (volume / CONST_SERVICE_BUDGET_FILENAME).write_text(json.dumps(window), encoding="utf-8")

    res = cli(["serve", "--service"])
    manager = server_starter.apps[0].state.service_manager

    assert (res.exit_code, manager.pause.halted(), manager.budget.spent()) == (0, True, 60)


@pytest.mark.usefixtures("service_settings")
def test_in_a_pod_the_service_reads_its_volume_only_when_it_holds_the_lease_of_the_rows(
    cli: Callable[..., Any], monkeypatch: pytest.MonkeyPatch, server_starter: Any
) -> None:
    """In a pod, the downward API gives `POD_NAME` and `POD_NAMESPACE`. `devops serve --service`
    then gives the Service the Lease roadmap-service-rows, with the pod name as the holder
    identity. The start reads no halt and removes no clone of a lane, because the old pod of a
    surge release can still use them (#6058)."""
    monkeypatch.setenv("POD_NAME", "roadmap-service-7fcb98569d-2szh4")
    monkeypatch.setenv("POD_NAMESPACE", "devops")
    volume = service_state_dir()
    retired = volume / REPO / "model-clone"
    retired.mkdir(parents=True)
    halt = {"identity": "devops-roadmap[bot]", "repo": REPO, "kind": "GitHubUnauthenticatedError"}
    (volume / CONST_SERVICE_HALT_FILENAME).write_text(json.dumps(halt), encoding="utf-8")

    res = cli(["serve", "--service"])
    manager = server_starter.apps[0].state.service_manager

    lease = manager.rows_lease
    assert (
        res.exit_code,
        (lease.name, lease.namespace, lease.identity, lease.held),
        manager.pause.halted(),
        retired.exists(),
    ) == (
        0,
        ("roadmap-service-rows", "devops", "roadmap-service-7fcb98569d-2szh4", False),
        False,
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
