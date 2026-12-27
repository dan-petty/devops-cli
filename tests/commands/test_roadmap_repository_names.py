"""The repository in the spans, the log records and the metrics of `devops roadmap sweep` and
`devops roadmap metrics` (#11757, #11826).

One pod of each command serves all repositories of `service.repos`, so only the telemetry can name
the repository. The setting holds a GitHub spelling with capitals, and each name in the telemetry
is casefolded.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import timedelta
from typing import Any

import pytest

from devops_cli.exceptions import GitHubUnauthenticatedError
from devops_cli.roadmap import sweep
from devops_cli.roadmap.item_trace import item_span
from devops_cli.roadmap.job_result import log_job_line
from devops_cli.roadmap.run import JobOutcome, JobRow
from devops_cli.telemetry import service_status
from tests.support.fakes.otlp import FakeCollector, plain_attributes
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore

pytestmark = pytest.mark.usefixtures("keyring_store")

REPO, KEY = "Example-Org/App", "example-org/app"
VCS = {
    "vcs.provider.name": "github",
    "vcs.owner.name": "example-org",
    "vcs.repository.name": "app",
}

Cli = Callable[..., Any]


@pytest.fixture(autouse=True)
def one_repository(
    config: Callable[..., Any],
    roadmap_store: InMemoryRoadmapStore,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`service.repos` holds one repository, and the status pages answer nothing."""
    del roadmap_store
    config(service={"repos": [REPO]})
    monkeypatch.setattr(service_status, "fetch_github_status", lambda: None)
    monkeypatch.setattr(service_status, "fetch_cloudflare_status", lambda: None)
    monkeypatch.setattr(service_status, "emit_service_status_telemetry", lambda *_: None)


@pytest.fixture
def failing_row(monkeypatch: pytest.MonkeyPatch) -> None:
    """The sweep has one due row. It works on one item and writes one line. Then GitHub refuses the
    identity, so the row and the sweep of the repository each log one record."""

    def work(*, repo: str, **_: Any) -> JobOutcome:
        with item_span("refine", repo, 7, own_trace=True):
            log_job_line("a line of the row")
        raise GitHubUnauthenticatedError("bad credentials")

    row = JobRow(name="refine", interval=timedelta(0), runner=work, first_run_due=True)
    monkeypatch.setattr(sweep, "SWEEP_ROWS", (row,))


def _exported(otlp: FakeCollector) -> list[tuple[str, Any]]:
    """The start of the text and the `repo` of each exported record of the roadmap code."""
    return [
        (record["body"]["stringValue"][:17], attributes.get("repo"))
        for record in otlp.log_records
        if (attributes := plain_attributes(record["attributes"]))["log.logger"].startswith(
            "devops_cli.roadmap."
        )
    ]


def _repo_labels(otlp: FakeCollector) -> dict[str, set[Any]]:
    """The `repo` values of each exported metric that has the label, by the name of the metric."""
    named: dict[str, set[Any]] = {}
    for metric in otlp.metrics:
        for attributes, _ in otlp.points(metric["name"]):
            if "repo" in attributes:
                named.setdefault(metric["name"], set()).add(attributes["repo"])
    return named


@pytest.mark.usefixtures("failing_row")
def test_each_span_of_a_sweep_names_its_repository(cli: Cli, otlp: FakeCollector) -> None:
    cli("roadmap", "sweep")

    named = {
        span.name: {
            name: value
            for name, value in span.attributes.items()
            if name.startswith("vcs.") or name == "service.repo"
        }
        for span in otlp.spans
        if span.name.startswith("service.")
    }
    assert named == {
        "service.step changes": VCS,
        "service.step comment_stamps": VCS,
        "service.row refine": VCS,
        "service.item refine": VCS,
    }


@pytest.mark.usefixtures("failing_row")
def test_each_log_line_of_a_sweep_names_its_repository(cli: Cli, otlp: FakeCollector) -> None:
    result = cli("roadmap", "sweep")

    lines = [json.loads(line) for line in result.stderr.splitlines() if line.startswith("{")]
    assert [(line["message"], line.get("repo")) for line in lines] == [("a line of the row", KEY)]
    assert _exported(otlp) == [
        ("a line of the row", KEY),
        ("The row refine of", KEY),
        ("The sweep of Exam", KEY),
    ]


def test_each_log_record_of_a_metrics_run_names_its_repository(
    cli: Cli, otlp: FakeCollector
) -> None:
    """The repository has no clone, so its metrics fail and the run logs one record. The command
    writes no JSON line, so the record leaves only through the OpenTelemetry handler."""
    result = cli("roadmap", "metrics")

    assert result.exit_code == 1, result.output
    assert _exported(otlp) == [("The metrics of Ex", KEY)]


@pytest.mark.usefixtures("failing_row")
def test_each_metric_of_a_sweep_names_its_repository(
    cli: Cli, otlp: FakeCollector, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One row is good and one fails (#11826)."""
    good = JobRow(
        name="premise",
        interval=timedelta(0),
        runner=lambda **_: JobOutcome(),
        first_run_due=True,
    )
    monkeypatch.setattr(sweep, "SWEEP_ROWS", (good, *sweep.SWEEP_ROWS))

    cli("roadmap", "sweep")

    assert _repo_labels(otlp) == {
        name: {KEY}
        for name in (
            "devops_cli_roadmap_row_seconds",
            "devops_cli_roadmap_step_seconds",
            "devops_cli_service_job_retry_after_seconds",
            "devops_cli_service_job_suspended",
            "devops_cli_service_jobs_total",
        )
    }


def test_each_metric_of_a_metrics_run_names_its_repository(cli: Cli, otlp: FakeCollector) -> None:
    cli("roadmap", "metrics")

    assert _repo_labels(otlp) == {"devops_cli_service_jobs_total": {KEY}}
