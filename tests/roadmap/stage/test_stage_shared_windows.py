"""Stage Jobs and runner Jobs admit GitHub requests through shared RequestWindows (#4563)."""

from __future__ import annotations

import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from fakeredis import FakeServer

from devops_cli.config.constants import CONST_ROADMAP_PHASE_STATE_FILE
from devops_cli.exceptions import SharedStateUnavailableError
from devops_cli.github.rate_limiter import (
    GitHubRateLimiter,
    get_github_rate_limiter,
    reset_github_rate_limiter,
)
from devops_cli.roadmap.implement.implement import ImplementTarget
from devops_cli.roadmap.implement.implement_phases import (
    ImplementState,
    prepare_implement,
    publish_implement,
)
from devops_cli.roadmap.phases.files import RunFolders, write_json
from devops_cli.roadmap.shared_state import (
    SENTINEL_KEY,
    RequestLimits,
    RequestWindows,
    SharedState,
)
from devops_cli.roadmap.stage.stage_job_phases import (
    StageState,
    prepare_stage_job,
    publish_stage_job,
)
from devops_cli.valkey.cache import ValkeyCacheTier
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.fakes.valkey import valkey_client_on

REPO = "example-org/repo1"
INSTALLATION = "42"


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
    tier = ValkeyCacheTier(valkey_client_on(server))
    monkeypatch.setattr("devops_cli.roadmap.shared_state.roadmap_state_tier", lambda: tier)
    monkeypatch.setattr(
        "devops_cli.roadmap.shared_state.installation_id_from_settings",
        lambda _repo=None: INSTALLATION,
    )
    monkeypatch.setattr(
        "devops_cli.roadmap.shared_state.request_limits_from_settings",
        lambda: RequestLimits(per_hour=50, content_per_minute=20, content_per_hour=100),
    )


@pytest.mark.usefixtures("clock")
def test_stage_job_admits_requests_through_shared_valkey_windows(
    monkeypatch: pytest.MonkeyPatch, server: FakeServer, tmp_path: Path
) -> None:
    _install_fake_tier(monkeypatch, server)
    store = InMemoryRoadmapStore(repo=REPO)
    folders = RunFolders(tmp_path / "run")
    folders.make()
    # Deadline already passed so prepare checks in and exits immediately after installing windows.
    past = datetime(2020, 1, 1, tzinfo=UTC)
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_STAGE_JOB_DEADLINE", past.isoformat())

    run = prepare_stage_job(store, folders, repo=REPO, item=1, now=datetime(2026, 1, 1, tzinfo=UTC))

    assert run is not None
    assert run.windows is not None
    limiter = GitHubRateLimiter(persist_path=None, min_interval=0.0, mutation_min_interval=0.0)
    limiter.update_quota("core", limit=5000, remaining=4999, reset_epoch=time.time() + 3600)
    limiter.acquire("core", is_mutation=False)
    limiter.acquire("core", is_mutation=True)

    observer = RequestWindows(
        valkey_client_on(server),
        INSTALLATION,
        RequestLimits(per_hour=50, content_per_minute=20, content_per_hour=100),
    )
    assert (observer.spent(content=False), observer.spent(content=True)) == (2, 1)


def test_stage_publish_uses_shared_windows_without_replaying_prepare_requests(
    monkeypatch: pytest.MonkeyPatch, server: FakeServer, tmp_path: Path
) -> None:
    _install_fake_tier(monkeypatch, server)
    store = InMemoryRoadmapStore(repo=REPO)
    folders = RunFolders(tmp_path / "run")
    folders.make()
    write_json(
        folders.state / CONST_ROADMAP_PHASE_STATE_FILE,
        StageState(
            repo=REPO,
            item=1,
            ended=True,
            end=0,
            result="staged",
            requests=7,
        ),
    )

    run = publish_stage_job(store, folders, repo=REPO, item=1)

    assert run.windows is not None
    observer = RequestWindows(
        valkey_client_on(server),
        INSTALLATION,
        RequestLimits(per_hour=50, content_per_minute=20, content_per_hour=100),
    )
    # Publish must not replay prepare's request count into Valkey.
    assert observer.spent(content=False) == 0


@pytest.mark.usefixtures("clock")
def test_runner_job_phases_install_shared_windows_and_skip_disk_ledger(
    monkeypatch: pytest.MonkeyPatch, server: FakeServer, tmp_path: Path
) -> None:
    _install_fake_tier(monkeypatch, server)
    store = InMemoryRoadmapStore(repo=REPO)
    number = store.seed_issue("Test item", labels=["priority/p1-high", "owner/agent"])
    item = store.item(number)
    assert item is not None
    target = ImplementTarget(item=item, branch=f"feat/{item.number}-test", pull=None)
    folders = RunFolders(tmp_path / "run")

    prepare_implement(store, REPO, target, folders)

    limiter = GitHubRateLimiter(persist_path=None, min_interval=0.0, mutation_min_interval=0.0)
    limiter.update_quota("core", limit=5000, remaining=4999, reset_epoch=time.time() + 3600)
    limiter.acquire("core", is_mutation=True)

    observer = RequestWindows(
        valkey_client_on(server),
        INSTALLATION,
        RequestLimits(per_hour=50, content_per_minute=20, content_per_hour=100),
    )
    assert (observer.spent(content=False), observer.spent(content=True)) == (1, 1)
    assert get_github_rate_limiter().persist_path is None

    # Publish also fails closed when sentinel is missing.
    valkey_client_on(server).execute("DEL", SENTINEL_KEY)
    state = ImplementState(repo=REPO, item=item.number, ended=False)
    with pytest.raises(SharedStateUnavailableError) as raised:
        publish_implement(store, state, folders)
    assert raised.value.exit_code == 75
