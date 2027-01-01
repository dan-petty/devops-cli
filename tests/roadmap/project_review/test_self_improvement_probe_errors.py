"""The self-improvement probe records each failed Prometheus, ConfigMap or Loki read as an error
entry with a `None` measurement, and the section renders the entries (#10908)."""

from __future__ import annotations

import re
import subprocess
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from devops_cli.config.settings import Settings, load_settings
from devops_cli.exceptions.base import DevOpsCLIError
from devops_cli.models.prometheus import PrometheusQueryResult, PrometheusSeries
from devops_cli.roadmap.project_review.closing_commit import ClosingCommitRecord
from devops_cli.roadmap.project_review.data import (
    Collection,
    ProjectNamespaces,
    ReviewData,
    ReviewWindow,
    SelfImprovementReview,
    WindowKind,
)
from devops_cli.roadmap.project_review.page import render_review_page
from devops_cli.roadmap.project_review.readers import Reads
from devops_cli.roadmap.project_review.self_improvement import (
    ProbeResult,
    _probe_retention_and_config,
    evaluate_self_improvement,
)
from devops_cli.roadmap.project_review.window import Tag
from devops_cli.roadmap.stores.listing_snapshot import LISTING_SCHEMA_KEY, ListingSnapshot
from devops_cli.roadmap.stores.store import IssueRecord

START = datetime(2026, 12, 7, tzinfo=UTC)
END = datetime(2026, 12, 14, tzinfo=UTC)
WINDOW = ReviewWindow(
    kind=WindowKind.WEEK,
    id="2026-W50",
    base_sha="a" * 40,
    head_sha="b" * 40,
    start=START,
    end=END,
    previous_id=None,
)
NAMESPACES = ProjectNamespaces(names=("devops",))
SECONDS = "604800s"
CONFIGMAP = "kube_configmap_metadata_resource_version"
LOWEST_TS = START.timestamp() - 86400

PromQuery = Callable[[str, str, str, datetime], PrometheusQueryResult]


def _settings() -> Settings:
    settings = load_settings()
    return settings.model_copy(
        update={
            "prometheus": settings.prometheus.model_copy(
                update={"url": "https://prometheus.example.com"}
            ),
            "loki": settings.loki.model_copy(update={"url": "https://loki.example.com"}),
        }
    )


def _answer(value: str) -> PrometheusQueryResult:
    return PrometheusQueryResult(
        status="success", series=[PrometheusSeries(metric={}, value=value)]
    )


def _git(cwd: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", "-C", str(cwd), *args], check=True, capture_output=True, text=True
    )
    return proc.stdout.strip()


def _prom(
    *, configmap: str | Exception = "2", lowest_ts: str | Exception = str(LOWEST_TS)
) -> PromQuery:
    """A Prometheus query function that raises the given error for the ConfigMap or the retention
    query, and answers the other one."""

    def prom(_url: str, _level: str, expr: str, _at: datetime) -> PrometheusQueryResult:
        outcome = configmap if CONFIGMAP in expr else lowest_ts
        if isinstance(outcome, Exception):
            raise outcome
        return _answer(outcome)

    return prom


def _loki(
    value: str | Exception = "7",
) -> Callable[[list[str], str, str], list[PrometheusQueryResult]]:
    """A Loki query function that raises the given error, or answers each query with the value."""

    def loki(queries: list[str], _url: str, _at: str) -> list[PrometheusQueryResult]:
        if isinstance(value, Exception):
            raise value
        return [_answer(value) for _ in queries]

    return loki


def _probe(
    prom: PromQuery | None = None,
    loki: Callable[[list[str], str, str], list[PrometheusQueryResult]] | None = None,
) -> ProbeResult:
    return _probe_retention_and_config(
        _settings(),
        WINDOW,
        SECONDS,
        Reads(),
        prom or _prom(),
        loki or _loki(),
        NAMESPACES,
    )


def test_a_failed_prometheus_retention_read_is_an_error_entry() -> None:
    result = _probe(_prom(lowest_ts=DevOpsCLIError("prometheus down")))

    assert result.errors == [
        {"status": "error", "probe": "prometheus", "message": "prometheus down"}
    ]
    assert result.prom_lowest_ts is None
    assert result.configmap_changes == 2


def test_a_failed_configmap_read_is_an_error_entry_with_no_count() -> None:
    result = _probe(_prom(configmap=DevOpsCLIError("configmap denied")))

    assert result.errors == [
        {"status": "error", "probe": "configmap", "message": "configmap denied"}
    ]
    assert result.configmap_changes is None
    assert result.prom_lowest_ts == datetime.fromtimestamp(LOWEST_TS, tz=UTC)


def test_a_probe_error_takes_the_first_line_of_the_reason() -> None:
    result = _probe(_prom(lowest_ts=DevOpsCLIError("prometheus down\n  retry later")))

    assert result.errors == [
        {"status": "error", "probe": "prometheus", "message": "prometheus down"}
    ]


def test_a_failed_loki_read_is_an_error_entry_with_no_probe_value() -> None:
    result = _probe(loki=_loki(DevOpsCLIError("loki down")))

    assert result.errors == [{"status": "error", "probe": "loki", "message": "loki down"}]
    assert result.loki_probe_ok is None


def test_probes_that_succeed_keep_their_values_and_add_no_error() -> None:
    result = _probe()

    assert result.errors == []
    assert result.prom_lowest_ts == datetime.fromtimestamp(LOWEST_TS, tz=UTC)
    assert result.configmap_changes == 2
    assert result.loki_probe_ok == 7.0


@pytest.mark.live("git")
def test_a_failed_configmap_read_adds_no_live_configmap_row_and_no_config_flag(
    tmp_path: Path,
) -> None:
    _git(tmp_path, "init", "-b", "main")
    _git(tmp_path, "config", "user.name", "Test User")
    _git(tmp_path, "config", "user.email", "test@example.com")
    target = tmp_path / "src.txt"
    target.write_text("v1\n", encoding="utf-8")
    _git(tmp_path, "add", "src.txt")
    _git(tmp_path, "commit", "-m", "fix(roadmap): probe error\n\nCloses example/project#7000")
    _git(tmp_path, "tag", "v0.200.0")
    sha = _git(tmp_path, "rev-parse", "HEAD")
    snapshot = ListingSnapshot(
        schema_key=LISTING_SCHEMA_KEY,
        repo="example/project",
        full_at=START - timedelta(days=7),
        watermark=END,
        issues=[
            IssueRecord(
                number=7000,
                title="fix(roadmap): probe error",
                url="https://example.com/issues/7000",
                body='<!-- devops-signal {"kind":"job_grade","job":"refine"} -->',
                state="closed",
                created_at=START - timedelta(days=2),
                closed_at=START + timedelta(days=1),
                updated_at=START + timedelta(days=1),
            )
        ],
    )
    review = evaluate_self_improvement(
        tmp_path,
        "example/project",
        WINDOW,
        _settings(),
        snapshot=snapshot,
        commits=[
            ClosingCommitRecord(
                sha=sha,
                merged_at=START,
                message="fix(roadmap): probe error",
                closing_items=(7000,),
                paths=("src/devops_cli/roadmap/job_result.py",),
            )
        ],
        tags=[Tag(name="v0.200.0", created=END)],
        namespaces=NAMESPACES,
        prometheus_fn=_prom(configmap=DevOpsCLIError("configmap denied")),
        loki_metrics_fn=_loki(),
        result_lines_fn=lambda *_args, **_kwargs: [],
        usage_records_fn=lambda *_args, **_kwargs: [],
        now=END,
    )

    assert review.probe_errors == [
        {"status": "error", "probe": "configmap", "message": "configmap denied"}
    ]
    assert all(row["sha"] != "live-configmap" for row in review.config_changes)
    assert review.effects
    assert all(
        not any(str(flag).startswith("config changed") for flag in row.get("flags", ()))
        for row in review.effects
    )


def _review_data(probe_errors: list[dict[str, object]]) -> ReviewData:
    return ReviewData(
        repo="example/project",
        window=WINDOW,
        facts=[],
        self_improvement=SelfImprovementReview(probe_errors=probe_errors),
        collection=Collection(reads={}, seconds=0.1),
    )


def test_the_section_renders_a_probe_errors_table() -> None:
    html_text = render_review_page(
        _review_data([{"status": "error", "probe": "prometheus", "message": "prometheus down"}])
    )

    table = re.search(r'aria-label="[^"]*Probe errors">.*?</table>', html_text, re.DOTALL)
    assert table is not None
    rows = table.group(0)
    assert "<th>Status</th>" in rows
    assert "<th>Probe</th>" in rows
    assert "<th>Message</th>" in rows
    assert "<td>error</td>" in rows
    assert "<td>prometheus</td>" in rows
    assert "<td>prometheus down</td>" in rows


def test_the_section_renders_no_probe_errors_table_with_no_error() -> None:
    html_text = render_review_page(_review_data([]))

    assert "Probe errors" not in html_text


def _interventions_review(
    tmp_path: Path, snapshot: ListingSnapshot | None
) -> SelfImprovementReview:
    return evaluate_self_improvement(
        tmp_path,
        "example/project",
        WINDOW,
        _settings(),
        snapshot=snapshot,
        prometheus_fn=_prom(),
        loki_metrics_fn=_loki(),
        result_lines_fn=lambda *_args, **_kwargs: [],
        usage_records_fn=lambda *_args, **_kwargs: [],
        now=END,
    )


def test_no_listing_snapshot_records_that_the_interventions_were_not_read(
    tmp_path: Path,
) -> None:
    """With no snapshot, the empty effect list is a missing reading and not a closed week."""
    assert _interventions_review(tmp_path, None).interventions_not_read is True


def test_a_listing_snapshot_records_that_the_interventions_were_read(tmp_path: Path) -> None:
    """A snapshot gives the effect list, so the interventions were read."""
    snapshot = ListingSnapshot(
        schema_key=LISTING_SCHEMA_KEY,
        repo="example/project",
        full_at=START - timedelta(days=7),
        watermark=END,
        issues=[],
    )
    assert _interventions_review(tmp_path, snapshot).interventions_not_read is False
