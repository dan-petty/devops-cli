"""Tests for maintenance window pause/resume commands, Service poll gate, and status endpoint (#7454)."""

from __future__ import annotations

import logging
import threading
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fakeredis import FakeServer, FakeValkey
from fastapi.testclient import TestClient

from devops_cli.config.constants import CONST_EXIT_TEMPFAIL
from devops_cli.config.settings import load_settings
from devops_cli.exceptions import ClusterJobError, RoadmapRunError, SharedStateUnavailableError
from devops_cli.exceptions.validation import ValidationError
from devops_cli.github.repo_ref import RepoRef, ServiceRow
from devops_cli.roadmap import job_launcher
from devops_cli.roadmap import pause as pause_mod
from devops_cli.roadmap.implement.implement_size import RunnerSize
from devops_cli.roadmap.job_launcher import RunnerUnit
from devops_cli.server.app import create_app
from devops_cli.server.service import TriggerBatch, create_service_app


def test_pause_writes_valkey_key_with_ttl(
    cli: Any,
    roadmap_state_valkey: Any,
    valkey_server: FakeServer,
    clock: Any,
) -> None:
    """`devops roadmap pause --until` writes `roadmap:pause` with UTC timestamp and exact TTL (#7454)."""
    now = datetime(2026, 11, 27, 17, 0, 0, tzinfo=UTC)
    clock.move_to(now)

    res = cli("roadmap", "pause", "--until", "2026-11-27T18:00:00Z")
    assert res.exit_code == 0, res.output

    raw_client = FakeValkey(server=valkey_server, decode_responses=True)
    assert raw_client.get("roadmap:pause") == "2026-11-27T18:00:00Z"
    assert raw_client.ttl("roadmap:pause") == 3600


def test_pause_without_until_exits_2_naming_until(cli: Any) -> None:
    """`devops roadmap pause` with no `--until` option exits 2 and names `--until` (#7454)."""
    res = cli("roadmap", "pause")
    assert res.exit_code == 2
    assert "--until" in res.output


def test_service_poll_skips_launch_while_paused_and_logs_end_time(
    cli: Any,
    roadmap_state_valkey: Any,
    valkey_server: FakeServer,
    clock: Any,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Service `_poll` while paused calls no `job_launcher.launch`, logs pause end time, and never evicts running Jobs (#7454)."""
    now = datetime(2026, 11, 27, 17, 0, 0, tzinfo=UTC)
    clock.move_to(now)
    from devops_cli.roadmap.shared_state import SharedState
    from tests.support.fakes.valkey import valkey_client_on

    SharedState(valkey_client_on(valkey_server), "default").write_sentinel()
    assert cli("roadmap", "pause", "--until", "2026-11-27T18:00:00Z").exit_code == 0

    launched: list[str] = []

    class _FakeClusterJobs:
        def cronjob(self, name: str) -> dict[str, Any]:
            return {"metadata": {"name": name}}

        def create(self, args: list[str], *, name: str, **_: Any) -> str:
            launched.append(name)
            return name

    def _spy_launch(jobs: Any, unit: RunnerUnit, *, cronjob: dict[str, Any] | None = None) -> str:
        launched.append(unit.name)
        return unit.name

    monkeypatch.setattr(job_launcher, "launch", _spy_launch)

    settings = load_settings()
    settings.service.repos = ["example/repo"]
    polls_run: list[str] = []
    ran_event = threading.Event()

    def _due_job(batch: TriggerBatch) -> None:
        polls_run.append(batch.repo)
        unit = RunnerUnit(
            row=ServiceRow.IMPLEMENT,
            repo=RepoRef("example/repo"),
            item=1,
            args=("roadmap", "implement"),
            size=RunnerSize(cpu="1", memory="5Gi", sample="small", peak_bytes=100),
            name="runner-1",
            deadline=3600,
        )
        if not job_launcher.is_service_poll_paused():
            job_launcher.launch(_FakeClusterJobs(), unit)
        ran_event.set()

    with caplog.at_level(logging.INFO):
        app = create_service_app(
            jobs={"implement": _due_job},
            settings=settings,
            webhook_secret="secret",
            clock=lambda: now,
        )
        with TestClient(app):
            assert ran_event.wait(timeout=5.0)

    assert polls_run
    assert launched == []
    assert "2026-11-27T18:00:00Z" in caplog.text


def test_resume_clears_pause_so_next_poll_launches(
    cli: Any,
    roadmap_state_valkey: Any,
    valkey_server: FakeServer,
    clock: Any,
) -> None:
    """`devops roadmap resume` deletes `roadmap:pause` so the next Service poll launches work (#7454)."""
    now = datetime(2026, 11, 27, 17, 0, 0, tzinfo=UTC)
    clock.move_to(now)
    from devops_cli.roadmap.shared_state import SharedState
    from tests.support.fakes.valkey import valkey_client_on

    SharedState(valkey_client_on(valkey_server), "default").write_sentinel()
    assert cli("roadmap", "pause", "--until", "2026-11-27T18:00:00Z").exit_code == 0

    raw_client = FakeValkey(server=valkey_server, decode_responses=True)
    assert raw_client.get("roadmap:pause") == "2026-11-27T18:00:00Z"

    res = cli("roadmap", "resume")
    assert res.exit_code == 0, res.output
    assert raw_client.get("roadmap:pause") is None
    assert not job_launcher.is_service_poll_paused()


def test_expired_pause_allows_next_poll_to_launch(
    cli: Any,
    roadmap_state_valkey: Any,
    valkey_server: FakeServer,
    clock: Any,
) -> None:
    """Once the pause end time passes, the key has expired and Service poll launches work (#7454)."""
    now = datetime(2026, 11, 27, 17, 0, 0, tzinfo=UTC)
    clock.move_to(now)
    assert cli("roadmap", "pause", "--until", "2026-11-27T17:01:00Z").exit_code == 0

    from devops_cli.roadmap.pause import read_maintenance_pause

    assert read_maintenance_pause(now=now) is not None
    after = now + timedelta(minutes=2)
    assert read_maintenance_pause(now=after) is None


def test_status_endpoint_shows_pause_until_when_active(
    cli: Any,
    roadmap_state_valkey: Any,
    clock: Any,
) -> None:
    """`GET /api/v1/status` includes `pause.until` in UTC when paused (#7454)."""
    now = datetime(2026, 11, 27, 17, 0, 0, tzinfo=UTC)
    clock.move_to(now)

    api_client = TestClient(create_app())
    assert api_client.get("/api/v1/status").json().get("pause") is None

    assert cli("roadmap", "pause", "--until", "2026-11-27T18:00:00Z").exit_code == 0

    body = api_client.get("/api/v1/status").json()
    assert body["pause"] == {"until": "2026-11-27T18:00:00Z"}

    assert cli("roadmap", "resume").exit_code == 0
    assert api_client.get("/api/v1/status").json().get("pause") is None


def test_pause_parsing_and_valkey_edge_cases(
    cli: Any,
    roadmap_state_valkey: Any,
    valkey_server: FakeServer,
    clock: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`pause.py` rejects empty/bad/past timestamps, handles naive UTC, and guards missing Valkey (#7454)."""
    now = datetime(2026, 11, 27, 17, 0, 0, tzinfo=UTC)
    clock.move_to(now)

    with pytest.raises(ValidationError, match="non-empty"):
        pause_mod.parse_pause_until("   ", now=now)
    with pytest.raises(ValidationError, match="Invalid --until"):
        pause_mod.parse_pause_until("not-a-timestamp", now=now)
    with pytest.raises(ValidationError, match="future"):
        pause_mod.parse_pause_until("2026-11-27T17:00:00Z", now=now)

    naive_until, ttl = pause_mod.parse_pause_until("2026-11-27T18:00:00", now=now)
    assert naive_until == datetime(2026, 11, 27, 18, 0, 0, tzinfo=UTC)
    assert ttl == 3600

    # Dry-run paths and resume when no pause key exists.
    dry_pause = cli("roadmap", "pause", "--until", "2026-11-27T18:00:00Z", "--dry-run")
    assert dry_pause.exit_code == 0
    assert "Would write roadmap:pause=" in dry_pause.output
    assert "2026-11-27T18:00:00Z" in dry_pause.output

    dry_resume = cli("roadmap", "resume", "--dry-run")
    assert dry_resume.exit_code == 0
    assert "Would unlink roadmap:pause" in dry_resume.output

    idle_resume = cli("roadmap", "resume")
    assert idle_resume.exit_code == 0
    assert "No roadmap maintenance pause was active." in idle_resume.output

    # Malformed value in Valkey is ignored safely by read_maintenance_pause.
    FakeValkey(server=valkey_server, decode_responses=True).set("roadmap:pause", "not-iso")
    assert pause_mod.read_maintenance_pause(now=now, tier=roadmap_state_valkey) is None

    # Missing Valkey configuration: reads return None, mutations fail loudly.
    monkeypatch.setattr(pause_mod, "roadmap_state_tier", lambda: None)
    assert pause_mod.read_maintenance_pause(now=now) is None
    with pytest.raises(RoadmapRunError, match="not configured"):
        pause_mod.pause_service("2026-11-27T18:00:00Z", now=now)
    with pytest.raises(RoadmapRunError, match="not configured"):
        pause_mod.resume_service()

    class _FailingTier:
        def set(self, key: str, value: str, *, ex: int | None = None) -> bool:
            return False

        def unlink(self, key: str) -> None:
            return None

    failing_tier: Any = _FailingTier()
    with pytest.raises(RoadmapRunError, match="Failed to write"):
        pause_mod.pause_service("2026-11-27T18:00:00Z", now=now, tier=failing_tier)
    with pytest.raises(RoadmapRunError, match="Failed to clear"):
        pause_mod.resume_service(tier=failing_tier)


def test_scheduled_run_read_gives_the_end_time_and_no_pause_for_a_miss(
    roadmap_state_valkey: Any,
    clock: Any,
) -> None:
    """`read_pause_for_scheduled_run` gives the end time of a pause in force, no pause for a
    missing key and no pause for an end time that has passed (#8979)."""
    now = datetime(2026, 11, 27, 17, 0, 0, tzinfo=UTC)
    clock.move_to(now)
    assert pause_mod.read_pause_for_scheduled_run(now=now) is None

    pause_mod.pause_service("2026-11-27T18:00:00Z", now=now)
    assert pause_mod.read_pause_for_scheduled_run(now=now) == datetime(
        2026, 11, 27, 18, 0, 0, tzinfo=UTC
    )
    after = datetime(2026, 11, 27, 19, 0, 0, tzinfo=UTC)
    assert pause_mod.read_pause_for_scheduled_run(now=after) is None

    pause_mod.resume_service()
    assert pause_mod.read_pause_for_scheduled_run(now=now) is None


def test_scheduled_run_read_fails_closed_with_no_tier_and_a_failed_read(
    clock: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`read_pause_for_scheduled_run` raises exit 75 with a message that names `roadmap.state`
    when the process holds no tier and when the store gives no reply (#8979)."""
    now = datetime(2026, 11, 27, 17, 0, 0, tzinfo=UTC)
    clock.move_to(now)

    class _FailedTier:
        def get_with_ttl(self, key: str) -> tuple[str | None, int] | None:
            return None

    configured = pause_mod.roadmap_state_tier
    monkeypatch.setattr(pause_mod, "roadmap_state_tier", lambda: None)
    with pytest.raises(SharedStateUnavailableError) as no_tier:
        pause_mod.read_pause_for_scheduled_run(now=now)
    monkeypatch.setattr(pause_mod, "roadmap_state_tier", configured)

    failed: Any = _FailedTier()
    with pytest.raises(SharedStateUnavailableError) as no_reply:
        pause_mod.read_pause_for_scheduled_run(now=now, tier=failed)

    for raised in (no_tier.value, no_reply.value):
        assert raised.exit_code == CONST_EXIT_TEMPFAIL
        assert "roadmap.state" in str(raised)


def test_manual_launch_proceeds_while_paused_and_service_poll_launch_blocks(
    roadmap_state_valkey: Any,
    clock: Any,
) -> None:
    """`job_launcher.launch` runs outside a Service poll round while paused, and refuses inside (#7454)."""
    now = datetime(2026, 11, 27, 17, 0, 0, tzinfo=UTC)
    clock.move_to(now)
    pause_mod.pause_service("2026-11-27T18:00:00Z", now=now)

    created: list[str] = []

    class _FakeClusterJobs:
        def create(self, args: list[str], *, name: str, **_: Any) -> str:
            created.append(name)
            return name

    unit = RunnerUnit(
        row=ServiceRow.IMPLEMENT,
        repo=RepoRef("example/repo"),
        item=2,
        args=("roadmap", "implement"),
        size=RunnerSize(cpu="1", memory="5Gi", sample="small", peak_bytes=100),
        name="manual-runner-2",
        deadline=3600,
    )

    # Outside `service_poll_context`, manual launch proceeds normally.
    assert job_launcher.is_service_poll_paused() is False
    assert job_launcher.launch(_FakeClusterJobs(), unit) == "manual-runner-2"
    assert created == ["manual-runner-2"]

    # Inside `service_poll_context`, `is_service_poll_paused()` is True and `launch` refuses.
    with pause_mod.service_poll_context(now_fn=lambda: now):
        assert job_launcher.is_service_poll_paused() is True
        with pytest.raises(ClusterJobError, match="maintenance pause"):
            job_launcher.launch(_FakeClusterJobs(), unit)
