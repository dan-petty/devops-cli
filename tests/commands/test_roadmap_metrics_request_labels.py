"""The `repo` and `row` labels of the GitHub requests that `devops roadmap metrics` sends (#11645).

GitHub is one `GitHubFake` for each repository, and the clones hold no tag, so each request is a
read of the metrics row.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from devops_cli.config.constants import CONST_GH_CLI
from devops_cli.roadmap.run import repo_clone_path
from devops_cli.telemetry import service_status
from devops_cli.telemetry.instruments import GITHUB_REQUESTS_TOTAL
from tests.support.fakes.git import GitFake
from tests.support.fakes.github_repository import GitHubFake
from tests.support.fakes.http import WebFake
from tests.support.fakes.otlp import FakeCollector
from tests.support.fakes.process import ProcessAnswer, ProcessCall

pytestmark = pytest.mark.usefixtures("keyring_store")

FIRST, SECOND = "example/first", "example/second"


@pytest.fixture(autouse=True)
def two_repositories(
    config: Callable[..., Any],
    git_fake: GitFake,
    web: WebFake,
    isolate_data_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Two repositories of `service.repos` on GitHub, each with one open issue and a clone."""
    repositories = {repo: GitHubFake(repo) for repo in (FIRST, SECOND)}
    for repo, github in repositories.items():
        github.seed_issue(1, "feat: add a door")
        github.serve_session(web)
        (repo_clone_path(isolate_data_dir, repo) / ".git").mkdir(parents=True)

    def answer(call: ProcessCall) -> ProcessAnswer:
        named = SECOND if any(SECOND in word for word in call.argv) else FIRST
        done = repositories[named](list(call.argv[1:]))
        return ProcessAnswer(returncode=done.returncode, stdout=done.stdout, stderr=done.stderr)

    git_fake.answer(CONST_GH_CLI, answer)
    git_fake.answer(["git", "tag"], ProcessAnswer(stdout=""))
    config(service={"repos": [FIRST, SECOND]})
    status = SimpleNamespace(ok=True)
    monkeypatch.setattr(service_status, "fetch_github_status", lambda: status)
    monkeypatch.setattr(service_status, "fetch_cloudflare_status", lambda: status)
    monkeypatch.setattr(service_status, "emit_service_status_telemetry", lambda *_: None)


def test_each_request_names_the_metrics_row_and_its_repository(
    cli: Callable[..., Any], web: WebFake, git_fake: GitFake, otlp: FakeCollector
) -> None:
    result = cli("roadmap", "metrics")

    assert result.exit_code == 0, result.output
    paths = [*web.requested, *(call.argv[-1] for call in git_fake.calls)]
    sent = {
        (repo, "metrics"): sum(f"repos/{repo}" in path for path in paths)
        for repo in (FIRST, SECOND)
    }
    counted: Counter[tuple[str, str]] = Counter()
    for labels, value in otlp.points(GITHUB_REQUESTS_TOTAL.name):
        counted[labels["repo"], labels["row"]] += int(value)
    assert min(sent.values()) > 0
    assert counted == sent
