"""The traffic reads that the pods of `devops roadmap metrics` share (#11664).

Each round of the row runs in a new pod, so a round here starts with no value in the memory of the
process. GitHub gives other values after the first round: a round that sends the values of the
first round did not read them again.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

import pytest
from fakeredis import FakeServer

from devops_cli.config.constants import CONST_GH_CLI
from devops_cli.github.metrics import reset_refused_paths, reset_traffic_reads
from devops_cli.roadmap.run import repo_clone_path
from devops_cli.telemetry import service_status
from devops_cli.telemetry.instruments import (
    PROJECT_STARS,
    PROJECT_TRAFFIC_CLONES,
    PROJECT_TRAFFIC_PATHS,
    PROJECT_TRAFFIC_REFERRERS,
    PROJECT_TRAFFIC_VIEWS,
)
from devops_cli.valkey.tiered import reset_tiered_mappings
from tests.support.fakes.git import GitFake
from tests.support.fakes.github_repository import GitHubFake
from tests.support.fakes.http import WebFake
from tests.support.fakes.otlp import FakeCollector
from tests.support.fakes.process import ProcessAnswer, ProcessCall

if TYPE_CHECKING:
    from devops_cli.valkey.cache import ValkeyCacheTier

pytestmark = pytest.mark.usefixtures("keyring_store")

REPO = "example/first"
TRAFFIC_READS = [
    f"repos/{REPO}",
    f"repos/{REPO}/traffic/views",
    f"repos/{REPO}/traffic/clones",
    f"repos/{REPO}/traffic/popular/referrers",
    f"repos/{REPO}/traffic/popular/paths",
]
GAUGES = (
    PROJECT_STARS,
    PROJECT_TRAFFIC_VIEWS,
    PROJECT_TRAFFIC_CLONES,
    PROJECT_TRAFFIC_REFERRERS,
    PROJECT_TRAFFIC_PATHS,
)


class _Rounds:
    """Rounds of the metrics row, each in a process of its own, over a GitHub whose traffic
    counts are `count`."""

    def __init__(self, cli: Callable[..., Any], git_fake: GitFake, otlp: FakeCollector) -> None:
        self.count = 7
        self._cli = cli
        self._git = git_fake
        self._otlp = otlp
        self._github = GitHubFake(REPO)
        self._github.seed_issue(1, "feat: add a door")
        git_fake.answer(CONST_GH_CLI, self._answer)
        git_fake.answer(["git", "tag"], ProcessAnswer(stdout=""))

    def serve_session(self, web: WebFake) -> None:
        self._github.serve_session(web)

    def _answer(self, call: ProcessCall) -> ProcessAnswer:
        counts = {"count": self.count, "uniques": self.count}
        bodies: list[Any] = [
            {"id": 5, "stargazers_count": self.count},
            counts,
            counts,
            [{"referrer": "example.com", **counts}],
            [{"path": "/", "title": "first", **counts}],
        ]
        if call.argv[-1] in TRAFFIC_READS:
            body = bodies[TRAFFIC_READS.index(call.argv[-1])]
            return ProcessAnswer(stdout=json.dumps(body))
        done = self._github(list(call.argv[1:]))
        return ProcessAnswer(returncode=done.returncode, stdout=done.stdout, stderr=done.stderr)

    def run(self) -> tuple[list[str], dict[str, list[float]]]:
        """The traffic reads that the round sent, and the values of each gauge."""
        reset_traffic_reads()
        reset_refused_paths()
        reset_tiered_mappings()
        self._otlp.clear()
        before = len(self._git.calls)

        result = self._cli("roadmap", "metrics")

        assert result.exit_code == 0, result.output
        sent = [call.argv[-1] for call in self._git.calls[before:]]
        return (
            [path for path in sent if path in TRAFFIC_READS],
            {gauge.name: [value for _, value in self._otlp.points(gauge.name)] for gauge in GAUGES},
        )


@pytest.fixture
def rounds(
    cli: Callable[..., Any],
    config: Callable[..., Any],
    git_fake: GitFake,
    web: WebFake,
    otlp: FakeCollector,
    isolate_data_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> _Rounds:
    """The rounds of a pod that sends the ACL user of the roadmap rows, for one repository."""
    (repo_clone_path(isolate_data_dir, REPO) / ".git").mkdir(parents=True)
    config(service={"repos": [REPO]}, valkey={"username": "sweep"})
    status = SimpleNamespace(ok=True)
    monkeypatch.setattr(service_status, "fetch_github_status", lambda: status)
    monkeypatch.setattr(service_status, "fetch_cloudflare_status", lambda: status)
    monkeypatch.setattr(service_status, "emit_service_status_telemetry", lambda *_: None)
    made = _Rounds(cli, git_fake, otlp)
    made.serve_session(web)
    return made


def _all(value: float) -> dict[str, list[float]]:
    return {gauge.name: [value] for gauge in GAUGES}


def test_the_round_of_a_new_pod_sends_the_held_traffic_and_no_traffic_request(
    rounds: _Rounds, shared_valkey: ValkeyCacheTier
) -> None:
    first = rounds.run()
    rounds.count = 8

    second = rounds.run()

    assert (first, second) == ((TRAFFIC_READS, _all(7)), ([], _all(7)))


def test_a_round_reads_the_traffic_while_the_shared_store_does_not_answer(
    rounds: _Rounds, shared_valkey: ValkeyCacheTier, valkey_server: FakeServer
) -> None:
    valkey_server.connected = False
    first = rounds.run()
    rounds.count = 8

    second = rounds.run()

    assert (first, second) == ((TRAFFIC_READS, _all(7)), (TRAFFIC_READS, _all(8)))
