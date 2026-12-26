"""The one clone of a repository that the sweep keeps, the metrics job reads and the cleanup of an
absent repository deletes (#11129).

Git is `SimulatedGit`, and GitHub is `GitHubFake`, so the two commands run on one data folder as the
sweep pod and the metrics pod run on one volume.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fakeredis import FakeServer

from devops_cli.config.constants import CONST_GITHUB_CLONE_URL
from devops_cli.github.repo_ref import RepoRef
from devops_cli.roadmap import sweep
from devops_cli.roadmap.run import JobOutcome, JobRow, repo_clone_path
from devops_cli.roadmap.shared_state import SENTINEL_KEY
from devops_cli.roadmap.sweep import absent_repo_waiting_key, cleanup_absent_repositories
from devops_cli.telemetry import service_status
from devops_cli.telemetry.instruments import PROJECT_COMMITS, PROJECT_STARS
from tests.support.fakes.git import GitFake
from tests.support.fakes.github import API
from tests.support.fakes.github_repository import GitHubFake
from tests.support.fakes.http import WebFake
from tests.support.fakes.otlp import FakeCollector
from tests.support.fakes.valkey import valkey_client_on
from tests.support.roadmap_run import SimulatedGit, bare_remote, git_in, serve_as

pytestmark = pytest.mark.usefixtures("keyring_store")

# GitHub ignores the case of a name, and `service.repos` can hold any spelling of it.
REPO = "Example/Roadmap"
NOW = datetime(2026, 12, 23, 12, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def one_repository(
    git_fake: GitFake,
    git_sim: SimulatedGit,
    web: WebFake,
    config: Callable[..., Any],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The one repository of `service.repos`, whose remote holds the tags v0.1.0 and v0.2.0."""
    remote = bare_remote(tmp_path)
    for tag in ("v0.1.0", "v0.2.0"):
        git_in(remote, "tag", tag, "main")
    serve_as(CONST_GITHUB_CLONE_URL.format(repo=REPO), remote)
    github = GitHubFake(REPO)
    github.install(git_fake)
    github.serve_session(web)
    # `ensure_checkout` reads the login and the id of the session for the author of a commit.
    author = {"login": "test-bot", "id": 4242}
    for path in ("user", "users/test-bot"):
        web.page(f"{API}/{path}", json.dumps(author), headers={"content-type": "application/json"})
    config(service={"repos": [REPO]})
    status = SimpleNamespace(ok=True)
    monkeypatch.setattr(service_status, "fetch_github_status", lambda: status)
    monkeypatch.setattr(service_status, "fetch_cloudflare_status", lambda: status)
    monkeypatch.setattr(service_status, "emit_service_status_telemetry", lambda *_: None)


@pytest.fixture
def cloned(monkeypatch: pytest.MonkeyPatch) -> list[Path]:
    """The clone that each sweep gave its one row, which needs a clone and is due in each run."""
    seen: list[Path] = []

    def read(*, clone_path: Path, **_: Any) -> JobOutcome:
        seen.append(clone_path)
        return JobOutcome()

    row = JobRow(
        name="cleanup", interval=timedelta(0), runner=read, first_run_due=True, needs_clone=True
    )
    monkeypatch.setattr(sweep, "SWEEP_ROWS", (row,))
    return seen


def _absent_since(days: int) -> Any:
    """A `valkey-roadmap` that waits for `REPO` since `days` days before `NOW`."""
    client = valkey_client_on(FakeServer(server_type="valkey"))
    ref = RepoRef(REPO)
    record = {"repo": ref.key, "first_absent_at": (NOW - timedelta(days=days)).isoformat()}
    client.set(absent_repo_waiting_key(ref), json.dumps(record))
    return client


def test_the_metrics_hold_the_tags_of_the_clone_that_the_sweep_made(
    cli: Callable[..., Any], cloned: list[Path], otlp: FakeCollector
) -> None:
    swept = cli("roadmap", "sweep")
    result = cli("roadmap", "metrics")

    assert (swept.exit_code, result.exit_code) == (0, 0), swept.output + result.output
    releases = [attributes["release"] for attributes, _value in otlp.points(PROJECT_COMMITS.name)]
    assert releases == ["v0.2.0", "v0.1.0"]


def test_metrics_with_no_clone_name_the_folder_and_the_repository(
    cli: Callable[..., Any],
    isolate_data_dir: Path,
    otlp: FakeCollector,
    caplog: pytest.LogCaptureFixture,
) -> None:
    result = cli("roadmap", "metrics")

    folder = isolate_data_dir / "roadmap" / "example" / "roadmap" / "clone"
    assert result.exit_code == 1, result.output
    assert (REPO in caplog.text, str(folder) in caplog.text) == (True, True)
    assert otlp.points(PROJECT_STARS.name) == []


def test_the_cleanup_deletes_the_clone_that_the_sweep_made(
    cli: Callable[..., Any], cloned: list[Path], isolate_data_dir: Path
) -> None:
    """The cleanup knows a repository only by the lower case name of its Valkey keys."""
    assert cli("roadmap", "sweep").exit_code == 0
    (clone,) = cloned
    assert (clone / ".git").is_dir()
    kept = repo_clone_path(isolate_data_dir, "Example/Other")
    kept.mkdir(parents=True)

    result = cleanup_absent_repositories(
        ["example/other"], client=_absent_since(days=8), data_dir=isolate_data_dir, now=NOW
    )

    assert (result.removed_clones, clone.exists()) == ((str(clone),), False)
    assert kept.is_dir()


@pytest.mark.parametrize(
    "configured",
    [
        pytest.param([REPO], id="configured"),
        pytest.param([REPO.lower()], id="configured in another case"),
        pytest.param([], id="empty list"),
    ],
)
def test_the_cleanup_keeps_the_clone_of_a_repository_that_is_not_absent(
    cli: Callable[..., Any], cloned: list[Path], isolate_data_dir: Path, configured: list[str]
) -> None:
    """An empty list names no repository to keep, so it shows a fault of the settings and not that
    each repository is absent."""
    assert cli("roadmap", "sweep").exit_code == 0

    result = cleanup_absent_repositories(
        configured, client=_absent_since(days=8), data_dir=isolate_data_dir, now=NOW
    )

    assert (result.cleaned, result.removed_clones) == ((), ())
    assert (cloned[0] / ".git").is_dir()


def test_the_sweep_cleanup_skips_a_window_key_and_deletes_the_clone_of_a_removed_repository(
    cli: Callable[..., Any],
    cloned: list[Path],
    isolate_data_dir: Path,
    roadmap_state_valkey: Any,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The cleanup skips a shared request window key and deletes the clone of a removed repository
    after the 7-day wait (#11222)."""
    client = roadmap_state_valkey.client
    client.set(SENTINEL_KEY, NOW.isoformat())
    window_key = "roadmap:v1:limits:LIMITER/abc/core/4000/1/hour"
    client.set(window_key, "1")
    gone = RepoRef("Zeta/Gone")
    record = {
        "repo": gone.key,
        "first_absent_at": (datetime.now(UTC) - timedelta(days=8)).isoformat(),
    }
    client.set(absent_repo_waiting_key(gone), json.dumps(record))
    clone = repo_clone_path(isolate_data_dir, gone.key)
    (clone / ".git").mkdir(parents=True)

    result = cli("roadmap", "sweep")

    assert result.exit_code == 0, result.output
    assert not clone.exists()
    assert "Absent repository cleanup failed after sweep" not in caplog.text
    assert client.get(window_key) == "1"
