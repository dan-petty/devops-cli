"""The roadmap step `task` admits its GitHub requests through shared RequestWindows (#11526)."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING, Any

import pytest
from fakeredis import FakeServer
from typer.testing import CliRunner

from devops_cli.commands.roadmap import app as roadmap_app
from devops_cli.github.rate_limiter import (
    get_github_rate_limiter,
    reset_github_rate_limiter,
)
from devops_cli.roadmap.shared_state import (
    SENTINEL_KEY,
    RequestLimits,
    RequestWindows,
    SharedState,
)
from devops_cli.roadmap.stores.store import ItemField, install_roadmap_store
from tests.support.fakes.github import github_json
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.fakes.valkey import valkey_client_on

if TYPE_CHECKING:
    from tests.support.fakes.github import GitHubApiFake

pytestmark = pytest.mark.usefixtures("keyring_store")

REPO = "example-org/repo1"
INSTALLATION = "42"
READY = {ItemField.STATUS: "Ready", ItemField.PRIORITY: "P2-Medium"}
LIMITS = RequestLimits(per_hour=50, content_per_minute=20, content_per_hour=100)


@pytest.fixture
def server() -> FakeServer:
    store = FakeServer(server_type="valkey")
    assert SharedState(valkey_client_on(store), INSTALLATION).write_sentinel()
    return store


@pytest.fixture(autouse=True)
def _reset_limiter() -> Any:
    reset_github_rate_limiter()
    yield
    reset_github_rate_limiter()


def _install_fake_tier(monkeypatch: pytest.MonkeyPatch, server: FakeServer) -> None:
    from devops_cli.valkey.cache import ValkeyCacheTier

    tier = ValkeyCacheTier(valkey_client_on(server))
    monkeypatch.setattr("devops_cli.roadmap.shared_state.roadmap_state_tier", lambda: tier)
    monkeypatch.setattr(
        "devops_cli.roadmap.shared_state.installation_id_from_settings",
        lambda _repo=None: INSTALLATION,
    )
    monkeypatch.setattr(
        "devops_cli.roadmap.shared_state.request_limits_from_settings",
        lambda: LIMITS,
    )


def _task_store() -> tuple[InMemoryRoadmapStore, int]:
    store = InMemoryRoadmapStore(repo=REPO)
    number = store.seed_issue("task: check it", labels=["type/task"], fields=READY)
    install_roadmap_store(lambda _repo, **_: store)
    return store, number


def _seed_quota() -> None:
    """Give the selected rate limiter a fresh `core` quota, so pacing sends no refresh."""
    get_github_rate_limiter().update_quota(
        "core", limit=5000, remaining=5000, reset_epoch=time.time() + 600.0
    )


def _step_with_one_read(monkeypatch: pytest.MonkeyPatch, github_api: GitHubApiFake) -> list[bool]:
    """Patch the agent to record the gate and send one read; return the recorded gate values."""
    from devops_cli.github.session import get_github_session
    from devops_cli.roadmap.task_agent import TaskRun

    github_api.route("GET", f"/repos/{REPO}/issues", github_json([]))
    recorded: list[bool] = []

    def run(chosen: Any) -> TaskRun:
        from devops_cli.github import rate_limiter

        recorded.append(rate_limiter._request_gate is not None)
        _seed_quota()
        get_github_session().rest("GET", f"/repos/{REPO}/issues")
        return TaskRun(result="planned")

    monkeypatch.setattr("devops_cli.commands.roadmap_step_task._agent_of", lambda *_: run)
    return recorded


def test_the_task_step_installs_the_shared_request_gate_before_its_first_request(
    monkeypatch: pytest.MonkeyPatch, server: FakeServer, github_api: GitHubApiFake
) -> None:
    _install_fake_tier(monkeypatch, server)
    _, number = _task_store()
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_TASK_MODE", "on")
    recorded = _step_with_one_read(monkeypatch, github_api)
    # Clear the ledger limiter that the github_api fixture opened, so only the step turns the
    # disk ledger off before a request selects the identity's limiter.
    reset_github_rate_limiter()

    result = CliRunner().invoke(
        roadmap_app, ["step", "task", "--repo", REPO, "--item", str(number)]
    )

    assert result.exit_code == 0, result.output
    assert recorded == [True]
    assert get_github_rate_limiter().persist_path is None


def test_the_task_step_read_takes_one_place_in_the_shared_windows(
    monkeypatch: pytest.MonkeyPatch, server: FakeServer, github_api: GitHubApiFake
) -> None:
    _install_fake_tier(monkeypatch, server)
    _, number = _task_store()
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_TASK_MODE", "on")
    _step_with_one_read(monkeypatch, github_api)

    result = CliRunner().invoke(
        roadmap_app, ["step", "task", "--repo", REPO, "--item", str(number)]
    )

    assert result.exit_code == 0, result.output
    observer = RequestWindows(valkey_client_on(server), INSTALLATION, LIMITS)
    assert observer.spent(content=False) == 1 == len(github_api.sent)


def test_the_task_step_installs_the_gate_before_the_run_task_store_read_with_no_agent(
    monkeypatch: pytest.MonkeyPatch, server: FakeServer, github_api: GitHubApiFake
) -> None:
    _install_fake_tier(monkeypatch, server)
    store, number = _task_store()
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_TASK_MODE", "plan")
    from devops_cli.github.session import get_github_session

    github_api.route("GET", f"/repos/{REPO}/issues", github_json([]))
    recorded: list[bool] = []
    original = store.open_issues

    def open_issues() -> list[Any]:
        from devops_cli.github import rate_limiter

        recorded.append(rate_limiter._request_gate is not None)
        _seed_quota()
        get_github_session().rest("GET", f"/repos/{REPO}/issues")
        return original()

    monkeypatch.setattr(store, "open_issues", open_issues)
    reset_github_rate_limiter()

    result = CliRunner().invoke(
        roadmap_app, ["step", "task", "--repo", REPO, "--item", str(number)]
    )

    assert result.exit_code == 0, result.output
    assert recorded == [True]
    observer = RequestWindows(valkey_client_on(server), INSTALLATION, LIMITS)
    assert observer.spent(content=False) == 1 == len(github_api.sent)


def test_the_task_step_fails_closed_when_the_sentinel_is_missing(
    monkeypatch: pytest.MonkeyPatch, server: FakeServer, github_api: GitHubApiFake
) -> None:
    _install_fake_tier(monkeypatch, server)
    _, number = _task_store()
    valkey_client_on(server).execute("DEL", SENTINEL_KEY)
    monkeypatch.setattr("devops_cli.core.process.acts_as_github_app", lambda: True)
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_TASK_MODE", "off")

    result = CliRunner().invoke(
        roadmap_app, ["step", "task", "--repo", REPO, "--item", str(number)]
    )

    assert result.exit_code == 75, result.output
    assert github_api.sent == []
