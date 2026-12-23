"""Tests for absent repository tracking and 7-day cleanup (#4603)."""

from __future__ import annotations

import contextlib
import hashlib
import inspect
import json
import logging
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fakeredis import FakeServer

from devops_cli.config.constants import CONST_ROADMAP_ABSENT_REPOSITORIES
from devops_cli.exceptions import ValidationError
from devops_cli.github.repo_ref import RepoRef
from devops_cli.roadmap import brain_audit, brain_upkeep
from devops_cli.roadmap.run import repo_clone_path
from devops_cli.roadmap.sweep import (
    _scan_unique_keys,
    absent_repo_waiting_key,
    cleanup_absent_repositories,
)
from devops_cli.telemetry.metrics import GLOBAL_METRICS
from tests.support.fakes.valkey import valkey_client_on

_NOW = datetime(2026, 12, 22, 4, 0, tzinfo=UTC)


def _seed_repo_keys(client: Any, repo: str) -> tuple[str, str]:
    ref = RepoRef(repo)
    exact_key = ref.valkey_key("schedule")
    prefixed_key = ref.valkey_key("brain-item", "1")
    client.set(exact_key, "{}")
    client.set(prefixed_key, "{}")
    return exact_key, prefixed_key


def test_first_absence_records_hashed_waiting_key_and_deletes_nothing(tmp_path: Path) -> None:
    """First absent sweep writes `roadmap:v1:absent:<sha256>` with no `/` and deletes nothing."""
    client = valkey_client_on(FakeServer(server_type="valkey"))
    absent_ref = RepoRef("Acme/OldRepo")
    exact_k, pref_k = _seed_repo_keys(client, absent_ref.display)
    clone_dir = repo_clone_path(tmp_path, absent_ref.display)
    clone_dir.mkdir(parents=True)
    (clone_dir / "README.md").write_text("hi", encoding="utf-8")

    result = cleanup_absent_repositories(
        ["Acme/ActiveRepo"], client=client, data_dir=tmp_path, now=_NOW
    )

    expected_wkey = f"roadmap:v1:absent:{hashlib.sha256(absent_ref.key.encode()).hexdigest()}"
    assert absent_repo_waiting_key(absent_ref) == expected_wkey
    assert "/" not in expected_wkey
    assert result.waiting == (absent_ref.key,)
    assert result.cleaned == ()
    assert client.get(exact_k) is not None
    assert client.get(pref_k) is not None
    assert (clone_dir / "README.md").is_file()
    raw = json.loads(client.get(expected_wkey))
    assert raw["repo"] == absent_ref.key
    assert GLOBAL_METRICS.get_gauge_value(CONST_ROADMAP_ABSENT_REPOSITORIES) == 1.0


def test_short_absence_keeps_keys_clone_and_waiting_key(tmp_path: Path) -> None:
    """After 3 days absent, keys, clone folder, and waiting key stay intact."""
    client = valkey_client_on(FakeServer(server_type="valkey"))
    absent_ref = RepoRef("Acme/OldRepo")
    exact_k, pref_k = _seed_repo_keys(client, absent_ref.display)
    wkey = absent_repo_waiting_key(absent_ref)
    client.set(
        wkey,
        json.dumps(
            {"repo": absent_ref.key, "first_absent_at": (_NOW - timedelta(days=3)).isoformat()}
        ),
    )
    clone_dir = repo_clone_path(tmp_path, absent_ref.display)
    clone_dir.mkdir(parents=True)
    (clone_dir / "data.txt").write_text("keep", encoding="utf-8")

    result = cleanup_absent_repositories(
        ["Acme/ActiveRepo"], client=client, data_dir=tmp_path, now=_NOW
    )

    assert result.cleaned == ()
    assert result.waiting == (absent_ref.key,)
    assert client.get(exact_k) is not None
    assert client.get(pref_k) is not None
    assert client.get(wkey) is not None
    assert (clone_dir / "data.txt").is_file()


def test_returning_repository_clears_waiting_key_and_keeps_data(tmp_path: Path) -> None:
    """When a waiting repository returns to `service.repos`, only its waiting key is deleted."""
    client = valkey_client_on(FakeServer(server_type="valkey"))
    ref = RepoRef("Acme/BackRepo")
    exact_k, pref_k = _seed_repo_keys(client, ref.display)
    wkey = absent_repo_waiting_key(ref)
    client.set(
        wkey,
        json.dumps({"repo": ref.key, "first_absent_at": (_NOW - timedelta(days=4)).isoformat()}),
    )

    result = cleanup_absent_repositories([ref.display], client=client, data_dir=tmp_path, now=_NOW)

    assert result.cleared == (ref.key,)
    assert result.waiting == ()
    assert client.get(wkey) is None
    assert client.get(exact_k) is not None
    assert client.get(pref_k) is not None
    assert GLOBAL_METRICS.get_gauge_value(CONST_ROADMAP_ABSENT_REPOSITORIES) == 0.0


def test_seven_day_cleanup_unlinks_both_patterns_removes_clone_and_logs_once(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """After 7 days absent, both `RepoRef` patterns and clone folder are removed and logged once."""
    client = valkey_client_on(FakeServer(server_type="valkey"))
    devops_client = valkey_client_on(FakeServer(server_type="valkey"))
    absent_ref = RepoRef("Acme/GoneRepo")
    active_ref = RepoRef("Acme/ActiveRepo")
    gone_exact, gone_pref = _seed_repo_keys(client, absent_ref.display)
    keep_exact, keep_pref = _seed_repo_keys(client, active_ref.display)
    devops_key = f"valkey:roadmap:v1:issue:{absent_ref.key}:1"
    devops_client.set(devops_key, "{}")
    wkey = absent_repo_waiting_key(absent_ref)
    client.set(
        wkey,
        json.dumps(
            {"repo": absent_ref.key, "first_absent_at": (_NOW - timedelta(days=7)).isoformat()}
        ),
    )
    clone_dir = repo_clone_path(tmp_path, absent_ref.display)
    clone_dir.mkdir(parents=True)
    (clone_dir / "file.txt").write_text("bye", encoding="utf-8")

    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.sweep"):
        result = cleanup_absent_repositories(
            [active_ref.display], client=client, data_dir=tmp_path, now=_NOW
        )

    assert result.cleaned == (absent_ref.key,)
    assert result.deleted_keys == 2
    assert result.waiting == ()
    assert client.get(gone_exact) is None
    assert client.get(gone_pref) is None
    assert client.get(wkey) is None
    assert client.get(keep_exact) is not None
    assert client.get(keep_pref) is not None
    assert devops_client.get(devops_key) is not None
    assert not clone_dir.exists()
    info_lines = [r.getMessage() for r in caplog.records if absent_ref.key in r.getMessage()]
    assert len(info_lines) == 1
    assert GLOBAL_METRICS.get_gauge_value(CONST_ROADMAP_ABSENT_REPOSITORIES) == 0.0


def test_duplicate_scan_entries_are_unlinked_once_and_counted_once() -> None:
    """Duplicate keys returned by `SCAN MATCH` are de-duplicated before `UNLINK`."""
    absent_ref = RepoRef("Acme/DupRepo")
    dup_key = absent_repo_waiting_key(absent_ref)
    exact_k = absent_ref.valkey_key("schedule")
    unlinked: list[str] = []

    class _DupClient:
        def scan(self, cursor: int | str = 0, match: str | None = None) -> tuple[int, list[str]]:
            _ = cursor
            if match == "roadmap:v1:absent:*":
                return 0, [dup_key, dup_key]
            if match == "roadmap:v1:*":
                return 0, [exact_k, exact_k, dup_key]
            return 0, [exact_k, exact_k]

        def get(self, key: str) -> str | None:
            if key == dup_key:
                return json.dumps(
                    {
                        "repo": absent_ref.key,
                        "first_absent_at": (_NOW - timedelta(days=8)).isoformat(),
                    }
                )
            return None

        def set(self, key: str, value: str) -> bool:
            _ = (key, value)
            return True

        def unlink(self, *keys: str) -> int:
            unlinked.extend(keys)
            return len(keys)

    result = cleanup_absent_repositories(
        ["Acme/ActiveRepo"],
        client=_DupClient(),  # type: ignore[arg-type]
        now=_NOW,
    )

    assert result.deleted_keys == 1
    assert unlinked == [exact_k, dup_key]


@pytest.mark.parametrize("configured", [[], ["Acme/ActiveRepo", "not a repository"]])
def test_an_empty_or_unreadable_list_changes_no_key_and_no_clone(
    tmp_path: Path, configured: list[str]
) -> None:
    """A list that names no repository, or that holds a bad name, is a fault of the settings. The
    wait of a repository is over, and it still keeps its keys and its clone (#11129)."""
    client = valkey_client_on(FakeServer(server_type="valkey"))
    absent_ref = RepoRef("Acme/OldRepo")
    _seed_repo_keys(client, absent_ref.display)
    record = {"repo": absent_ref.key, "first_absent_at": (_NOW - timedelta(days=8)).isoformat()}
    client.set(absent_repo_waiting_key(absent_ref), json.dumps(record))
    clone_dir = repo_clone_path(tmp_path, absent_ref.display)
    clone_dir.mkdir(parents=True)
    keys = _scan_unique_keys(client, "*")

    with contextlib.suppress(ValidationError):
        cleanup_absent_repositories(configured, client=client, data_dir=tmp_path, now=_NOW)

    assert (_scan_unique_keys(client, "*"), clone_dir.is_dir()) == (keys, True)


def test_gauge_counts_waiting_repositories() -> None:
    """`roadmap_absent_repositories` equals the number of waiting keys."""
    client = valkey_client_on(FakeServer(server_type="valkey"))
    _seed_repo_keys(client, "Acme/One")
    _seed_repo_keys(client, "Acme/Two")
    _seed_repo_keys(client, "Acme/Keep")

    result = cleanup_absent_repositories(["Acme/Keep"], client=client, now=_NOW)

    assert len(result.waiting) == 2
    assert GLOBAL_METRICS.get_gauge_value(CONST_ROADMAP_ABSENT_REPOSITORIES) == 2.0


def test_brain_repair_has_no_off_repo_path() -> None:
    """`brain_upkeep` and `brain_audit` hold no `off_repos` cleanup path (#4603)."""
    sig = inspect.signature(brain_upkeep.run_repair)
    assert "off_repos" not in sig.parameters
    assert not hasattr(brain_upkeep, "_delete_off_repo_keys")
    assert "deleted_off_repo" not in brain_audit.BrainRunResult.__dataclass_fields__


def test_seven_day_cleanup_uses_brain_client_for_brain_keys(tmp_path: Path) -> None:
    """When `brain_client` is given, `roadmap:v1:brain-*` keys are unlinked through it (#11134)."""
    state_client = valkey_client_on(FakeServer(server_type="valkey"))
    absent_ref = RepoRef("Acme/OldRepo")
    exact_k, brain_k = _seed_repo_keys(state_client, absent_ref.display)
    wkey = absent_repo_waiting_key(absent_ref)
    state_client.set(
        wkey,
        json.dumps(
            {"repo": absent_ref.key, "first_absent_at": (_NOW - timedelta(days=8)).isoformat()}
        ),
    )
    brain_unlinked: list[str] = []

    class _BrainFake:
        def unlink(self, *keys: str) -> int:
            brain_unlinked.extend(keys)
            return len(keys)

    result = cleanup_absent_repositories(
        ["Acme/ActiveRepo"],
        client=state_client,
        brain_client=_BrainFake(),  # type: ignore[arg-type]
        data_dir=tmp_path,
        now=_NOW,
    )

    assert result.cleaned == (absent_ref.key,)
    assert state_client.get(exact_k) is None
    assert state_client.get(wkey) is None
    assert brain_unlinked == [brain_k]


def test_sweep_cmd_runs_cleanup_only_without_repo_flag(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """`sweep_cmd` runs absent-repo cleanup once for all repos, and never with `--repo` (#11134)."""
    from devops_cli.commands import roadmap_jobs
    from devops_cli.config.settings import Settings
    from devops_cli.roadmap.sweep import SweepResult

    settings = Settings()
    settings.service.repos = ["Acme/ActiveRepo"]
    cleaned_calls: list[list[str]] = []

    monkeypatch.setattr("devops_cli.config.settings.load_settings", lambda: settings)
    monkeypatch.setattr(roadmap_jobs, "lane_listing", lambda *_a, **_kw: object())
    monkeypatch.setattr(
        roadmap_jobs,
        "_sweep_repository",
        lambda target, _listing, _event: SweepResult(repo=target, ran=("watch",)),
    )
    monkeypatch.setattr("devops_cli.roadmap.run.service_state_dir", lambda: tmp_path)
    monkeypatch.setattr(
        "devops_cli.roadmap.sweep.cleanup_absent_repositories",
        lambda repos, **_kw: cleaned_calls.append(list(repos)),
    )

    roadmap_jobs.sweep_cmd(repo="")
    roadmap_jobs.sweep_cmd(repo="Acme/ActiveRepo")

    assert cleaned_calls == [["Acme/ActiveRepo"]]


def test_run_absent_repo_cleanup_uses_brain_password_and_swallows_errors(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """`_run_absent_repo_cleanup` builds a `brain` client from env and logs failures (#11134)."""
    from devops_cli.commands import roadmap_jobs

    seen: list[tuple[str, object]] = []
    brain_marker = object()

    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_STATE_BRAIN_PASSWORD", "test-brain-pass")
    monkeypatch.setattr(
        "devops_cli.valkey.cache.roadmap_state_client_as",
        lambda user, _pw: seen.append((user, "connected")) or brain_marker,
    )

    def _fail_cleanup(repos: object, **kw: object) -> None:
        seen.append(("cleanup", kw.get("brain_client")))
        raise RuntimeError(f"boom for {repos}")

    monkeypatch.setattr(
        "devops_cli.roadmap.sweep.cleanup_absent_repositories",
        _fail_cleanup,
    )

    with caplog.at_level(logging.ERROR):
        roadmap_jobs._run_absent_repo_cleanup(["Acme/ActiveRepo"], tmp_path)

    assert seen == [("brain", "connected"), ("cleanup", brain_marker)]
    assert "Absent repository cleanup failed after sweep" in caplog.text
