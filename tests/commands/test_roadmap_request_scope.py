"""`devops roadmap sweep` names each repository and the row of each pass in the GitHub request
counter (#11663).

The sweep of a repository enters `request_scope(repo=<repository>, row="sweep")`, so the requests
of the pass itself count under `sweep`, and each due row keeps its own row under the repository.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from devops_cli.config.constants import CONST_GITHUB_CLONE_URL
from devops_cli.github.session import get_github_session
from devops_cli.roadmap import sweep
from devops_cli.roadmap.run import JobOutcome, JobRow
from devops_cli.telemetry import service_status
from devops_cli.telemetry.instruments import GITHUB_REQUESTS_TOTAL
from tests.support.fakes.git import GitFake
from tests.support.fakes.github import API
from tests.support.fakes.github_repository import GitHubFake
from tests.support.fakes.http import WebFake
from tests.support.fakes.otlp import FakeCollector
from tests.support.roadmap_run import SimulatedGit, bare_remote, git_in, serve_as

pytestmark = pytest.mark.usefixtures("keyring_store")

REPOS = ("example/one", "example/two")


@pytest.fixture
def two_repositories(
    git_fake: GitFake,
    git_sim: SimulatedGit,
    web: WebFake,
    config: Callable[..., Any],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`service.repos` holds two repositories, each with a GitHub fake and a clone remote."""
    del git_sim
    for number, repo in enumerate(REPOS):
        remote = bare_remote(tmp_path / f"remote-{number}")
        for tag in ("v0.1.0", "v0.2.0"):
            git_in(remote, "tag", tag, "main")
        serve_as(CONST_GITHUB_CLONE_URL.format(repo=repo), remote)
        github = GitHubFake(repo)
        github.install(git_fake)
        github.serve_session(web)
        author = {"login": "test-bot", "id": 4242}
        for path in ("user", "users/test-bot"):
            web.page(
                f"{API}/{path}", json.dumps(author), headers={"content-type": "application/json"}
            )
    config(service={"repos": list(REPOS)})
    status = SimpleNamespace(ok=True)
    monkeypatch.setattr(service_status, "fetch_github_status", lambda: status)
    monkeypatch.setattr(service_status, "fetch_cloudflare_status", lambda: status)
    monkeypatch.setattr(service_status, "emit_service_status_telemetry", lambda *_: None)


@pytest.fixture
def due_row(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """One due row of each repository whose runner sends a GitHub request."""
    asked: list[str] = []

    def read(*, repo: str, **_: Any) -> JobOutcome:
        get_github_session().rest("GET", f"/repos/{repo}/issues")
        asked.append(repo)
        return JobOutcome()

    row = JobRow(
        name="cleanup", interval=timedelta(0), runner=read, first_run_due=True, needs_clone=False
    )
    monkeypatch.setattr(sweep, "SWEEP_ROWS", (row,))
    return asked


@pytest.fixture
def pass_requests(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """The store read of each pass sends one GitHub request outside any due row."""
    from devops_cli.roadmap.stores import store as stores

    asked: list[str] = []
    real = stores.get_roadmap_store

    class _Store:
        def __init__(self, target: str, inner: Any) -> None:
            self._target = target
            self._inner = inner

        def open_items(self, *args: Any, **kwargs: Any) -> Any:
            if self._target not in asked:
                get_github_session().rest("GET", f"/repos/{self._target}/issues")
                asked.append(self._target)
            return self._inner.open_items(*args, **kwargs)

        def __getattr__(self, name: str) -> Any:
            return getattr(self._inner, name)

    def get_store(target: str, **kwargs: Any) -> Any:
        return _Store(target, real(target, **kwargs))

    monkeypatch.setattr(stores, "get_roadmap_store", get_store)
    return asked


def test_the_sweep_names_the_repository_of_each_request(
    cli: Callable[..., Any],
    two_repositories: None,
    due_row: list[str],
    pass_requests: list[str],
    otlp: FakeCollector,
) -> None:
    result = cli("roadmap", "sweep")

    assert result.exit_code == 0, result.output
    assert sorted(due_row) == sorted(REPOS)
    assert sorted(pass_requests) == sorted(REPOS)
    counted = {
        (labels["repo"], labels["row"]) for labels, _ in otlp.points(GITHUB_REQUESTS_TOTAL.name)
    }
    assert counted == {(repo, row) for repo in REPOS for row in ("cleanup", "sweep")}
