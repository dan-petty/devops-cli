"""Tests for SRE SLO tables, low-sample rule, incident triggers, and T10 timelines (#4714), and
for the skip of the always-firing `Watchdog` alert (#8174)."""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs

import httpx2
import pytest

from devops_cli.config.settings import RoadmapIncidentTriggersConfig
from devops_cli.lang import MESSAGES
from devops_cli.models.prometheus import PrometheusQueryResult, PrometheusSeries
from devops_cli.roadmap.project_review.data import (
    FactStatus,
    ProjectNamespaces,
    ReviewData,
    ReviewWindow,
    WindowKind,
    write_review,
)
from devops_cli.roadmap.project_review.git_read import Commit, FileChange
from devops_cli.roadmap.project_review.review import render_review
from devops_cli.roadmap.project_review.sre import _evaluate_alert_series, evaluate_sre
from devops_cli.roadmap.project_review.window import Tag
from tests.support.fakes.http import WebFake

REPO = "dan-petty/devops-cli"
PROM_URL = "http://prometheus.example.com:9090"
LOKI_URL = "http://loki.example.com:3100"
START = datetime(2026, 11, 4, 0, 0, 0, tzinfo=UTC)
END = datetime(2026, 11, 11, 0, 0, 0, tzinfo=UTC)
WINDOW = ReviewWindow(
    kind=WindowKind.PERIOD,
    id="2026-11-04..2026-11-11",
    base_sha="a" * 40,
    head_sha="b" * 40,
    start=START,
    end=END,
    previous_id=None,
)


def _write_slo_spec(
    slo_dir: Path,
    *,
    filename: str = "service-availability.yaml",
    service: str = "service",
    name: str = "availability",
    objective: float = 99.0,
    error_metric: str = "svc_errors_total",
    total_metric: str = "svc_requests_total",
) -> Path:
    slo_dir.mkdir(parents=True, exist_ok=True)
    path = slo_dir / filename
    path.write_text(
        f"""\
version: "prometheus/v1"
service: {service}
slos:
  - name: {name}
    objective: {objective}
    description: Good requests over total requests.
    sli:
      events:
        error_query: sum(increase({error_metric}[{{{{.window}}}}]))
        total_query: sum(increase({total_metric}[{{{{.window}}}}]))
""",
        encoding="utf-8",
    )
    return path


def _matrix(
    series: list[tuple[dict[str, str], list[tuple[float, str]]]],
) -> httpx2.Response:
    return httpx2.Response(
        200,
        json={
            "status": "success",
            "data": {
                "resultType": "matrix",
                "result": [{"metric": labels, "values": values} for labels, values in series],
            },
        },
    )


def _prom_router(
    responses: Callable[
        [str, dict[str, str]], list[tuple[dict[str, str], list[tuple[float, str]]]]
    ],
) -> Callable[[httpx2.Request], httpx2.Response]:
    def _handle(request: httpx2.Request) -> httpx2.Response:
        params = {k: v[0] for k, v in parse_qs(request.url.query.decode()).items()}
        query = params.get("query", "")
        return _matrix(responses(query, params))

    return _handle


def test_three_bad_events_in_five_events_gives_burn_60_and_low_sample_without_incident(
    web: WebFake, tmp_path: Path
) -> None:
    slo_dir = tmp_path / "slos"
    _write_slo_spec(slo_dir, objective=99.0)
    end_ts = END.timestamp()

    def _answer(
        query: str, _params: dict[str, str]
    ) -> list[tuple[dict[str, str], list[tuple[float, str]]]]:
        if "svc_errors_total" in query:
            return [({}, [(end_ts, "3")])]
        if "svc_requests_total" in query:
            return [({}, [(end_ts, "5")])]
        return []

    web.serve(_prom_router(_answer))

    sre = evaluate_sre(
        checkout=tmp_path,
        repo=REPO,
        window=WINDOW,
        prometheus_url=PROM_URL,
        slo_dir=slo_dir,
        commits=[],
        tags=[],
        now=END,
    )

    assert len(sre.slos) == 1
    row = sre.slos[0]
    assert row.burn_rate is not None
    assert row.burn_rate.value == pytest.approx(60.0)
    assert row.status == "low sample"
    assert sre.incident is None


def test_each_slo_query_of_the_review_counts_real_samples(web: WebFake, tmp_path: Path) -> None:
    """The review reads the events of an SLO as a count, so each of its SLO queries uses an
    `anchored` range. A bare range reads the 1 event of a short pod as 1.5 (#11126)."""
    slo_dir = tmp_path / "slos"
    _write_slo_spec(slo_dir, objective=99.0)
    sent: list[str] = []

    def _answer(
        query: str, _params: dict[str, str]
    ) -> list[tuple[dict[str, str], list[tuple[float, str]]]]:
        sent.append(query)
        return []

    web.serve(_prom_router(_answer))

    evaluate_sre(
        checkout=tmp_path,
        repo=REPO,
        window=WINDOW,
        prometheus_url=PROM_URL,
        slo_dir=slo_dir,
        commits=[],
        tags=[],
        now=END,
    )

    slo_queries = [query for query in sent if "increase(svc_" in query]
    assert slo_queries != []
    assert [query for query in slo_queries if "] anchored)" not in query] == []


def test_nineteen_events_with_high_burn_rate_stays_low_sample_with_no_incident(
    web: WebFake, tmp_path: Path
) -> None:
    slo_dir = tmp_path / "slos"
    _write_slo_spec(slo_dir, objective=99.0)
    end_ts = END.timestamp()

    # 19 total, bad = 2.736 => error_ratio = 0.144 => burn_rate = 14.4 at 0.99 objective.
    def _answer(
        query: str, _params: dict[str, str]
    ) -> list[tuple[dict[str, str], list[tuple[float, str]]]]:
        if "svc_errors_total" in query:
            return [({}, [(end_ts, "2.736")])]
        if "svc_requests_total" in query:
            return [({}, [(end_ts, "19")])]
        return []

    web.serve(_prom_router(_answer))

    sre = evaluate_sre(
        checkout=tmp_path,
        repo=REPO,
        window=WINDOW,
        prometheus_url=PROM_URL,
        slo_dir=slo_dir,
        commits=[],
        tags=[],
        now=END,
    )

    assert sre.slos[0].status == "low sample"
    assert sre.incident is None


@pytest.mark.parametrize(
    ("bad_1h", "triggers", "expect_incident"),
    [
        pytest.param("2.88", None, True, id="default-14.4x-triggers"),
        pytest.param(
            "1.8",
            RoadmapIncidentTriggersConfig(burn_rate=10.0),
            False,
            id="custom-10x-ignores-9x",
        ),
    ],
)
def test_burn_rate_trigger_fires_at_default_14_4_and_respects_custom_threshold(
    web: WebFake,
    tmp_path: Path,
    bad_1h: str,
    triggers: RoadmapIncidentTriggersConfig | None,
    expect_incident: bool,
) -> None:
    slo_dir = tmp_path / "slos"
    _write_slo_spec(slo_dir, objective=99.0)
    end_ts = END.timestamp()
    t1 = (END - timedelta(hours=1)).timestamp()

    def _answer(
        query: str, _params: dict[str, str]
    ) -> list[tuple[dict[str, str], list[tuple[float, str]]]]:
        if "[1h]" in query and "svc_errors_total" in query:
            return [({}, [(t1, bad_1h), (end_ts, bad_1h)])]
        if "[1h]" in query and "svc_requests_total" in query:
            return [({}, [(t1, "20"), (end_ts, "20")])]
        if "svc_errors_total" in query:
            return [({}, [(end_ts, "0.05")])]
        if "svc_requests_total" in query:
            return [({}, [(end_ts, "20")])]
        return []

    web.serve(_prom_router(_answer))

    sre = evaluate_sre(
        checkout=tmp_path,
        repo=REPO,
        window=WINDOW,
        prometheus_url=PROM_URL,
        slo_dir=slo_dir,
        triggers=triggers,
        commits=[],
        tags=[],
        now=END,
    )
    assert (sre.incident is not None) is expect_incident


def test_fifty_percent_budget_used_triggers_incident(web: WebFake, tmp_path: Path) -> None:
    slo_dir = tmp_path / "slos"
    _write_slo_spec(slo_dir, objective=99.0)
    end_ts = END.timestamp()

    # 100 events at 0.99 -> budget = 1.0; 0.5 bad -> 50% budget used -> incident!
    def _answer(
        query: str, _params: dict[str, str]
    ) -> list[tuple[dict[str, str], list[tuple[float, str]]]]:
        if "[1h]" in query:
            return []
        if "svc_errors_total" in query:
            return [({}, [(end_ts, "0.5")])]
        if "svc_requests_total" in query:
            return [({}, [(end_ts, "100")])]
        return []

    web.serve(_prom_router(_answer))

    sre = evaluate_sre(
        checkout=tmp_path,
        repo=REPO,
        window=WINDOW,
        prometheus_url=PROM_URL,
        slo_dir=slo_dir,
        commits=[],
        tags=[],
        now=END,
    )
    assert sre.slos[0].budget_used.value == pytest.approx(0.5)
    assert sre.incident is not None
    assert "50.0% of error budget" in sre.incident.triggers[0]


def test_nodenotready_for_thirty_minutes_adds_incident_while_fifteen_does_not(
    web: WebFake, tmp_path: Path
) -> None:
    slo_dir = tmp_path / "slos"
    base_ts = START.timestamp() + 3600

    # 6 samples at 5-minute spacing => 30 minutes firing.
    samples_30m = [(base_ts + idx * 300, "1") for idx in range(6)]
    web.serve(
        _prom_router(
            lambda query, _p: (
                [({"alertname": "NodeNotReady", "severity": "warning"}, samples_30m)]
                if "ALERTS" in query
                else []
            )
        )
    )
    fired = evaluate_sre(
        checkout=tmp_path,
        repo=REPO,
        window=WINDOW,
        prometheus_url=PROM_URL,
        slo_dir=slo_dir,
        commits=[],
        tags=[],
        now=END,
    )
    assert fired.incident is not None

    samples_15m = [(base_ts + idx * 300, "1") for idx in range(3)]
    web.servers.clear()
    web.serve(
        _prom_router(
            lambda query, _p: (
                [({"alertname": "NodeNotReady", "severity": "warning"}, samples_15m)]
                if "ALERTS" in query
                else []
            )
        )
    )
    too_short = evaluate_sre(
        checkout=tmp_path,
        repo=REPO,
        window=WINDOW,
        prometheus_url=PROM_URL,
        slo_dir=slo_dir,
        commits=[],
        tags=[],
        now=END,
    )
    assert too_short.incident is None


def _firing_series(alertname: str, severity: str, *, samples: int = 6) -> PrometheusSeries:
    """A series of `alertname` that fires at 5 min steps from an hour into the window."""
    base_ts = START.timestamp() + 3600
    return PrometheusSeries(
        labels={"alertname": alertname, "severity": severity},
        values=[(base_ts + index * 300, "1") for index in range(samples)],
    )


def test_a_firing_watchdog_series_and_one_other_alert_give_one_timeline_entry() -> None:
    """Prometheus and kube-prometheus-stack fire `Watchdog` on purpose as a dead man's switch, so
    the review leaves it out and keeps each other alert at its severity (#8174)."""
    result = PrometheusQueryResult(
        status="success",
        series=[_firing_series("Watchdog", "warning"), _firing_series("HighLatency", "warning")],
    )

    triggers, timeline = _evaluate_alert_series(result, 5.0)

    assert ([entry.event for entry in timeline], triggers) == (
        ["ALERTS firing: HighLatency (severity=warning)"],
        [],
    )


def test_a_critical_alert_over_the_threshold_raises_a_trigger_with_no_watchdog_entry() -> None:
    """A critical alert keeps its incident trigger, and the `Watchdog` alert of the same window
    stays out of the timeline (#8174). Two samples 5 min apart fire for 10 min, which is past the
    critical threshold of 5 min."""
    result = PrometheusQueryResult(
        status="success",
        series=[
            _firing_series("Watchdog", "warning"),
            _firing_series("APIDown", "critical", samples=2),
        ],
    )

    triggers, timeline = _evaluate_alert_series(result, 5.0)

    assert [entry.event for entry in timeline] == ["ALERTS firing: APIDown (severity=critical)"]
    assert len(triggers) == 1
    assert "APIDown" in triggers[0]


def test_a_firing_watchdog_series_alone_gives_no_timeline_and_no_trigger() -> None:
    """A window that holds only the `Watchdog` alert has no incident event (#8174)."""
    result = PrometheusQueryResult(status="success", series=[_firing_series("Watchdog", "warning")])

    triggers, timeline = _evaluate_alert_series(result, 5.0)

    assert (triggers, timeline) == ([], [])


def test_revert_commit_on_main_adds_incident_and_utc_timeline_entry(
    web: WebFake, tmp_path: Path
) -> None:
    slo_dir = tmp_path / "slos"
    web.serve(_prom_router(lambda _q, _p: []))
    revert_time = START + timedelta(days=2, hours=3)
    commit = Commit(
        sha="1" * 40,
        time=revert_time,
        subject='Revert "feat(roadmap): change scheduler (#7100)"',
        changes=(FileChange("src/devops_cli/roadmap/run.py", 1, 5),),
    )

    sre = evaluate_sre(
        checkout=tmp_path,
        repo=REPO,
        window=WINDOW,
        prometheus_url=PROM_URL,
        slo_dir=slo_dir,
        commits=[commit],
        tags=[],
        now=END,
    )

    assert sre.incident is not None
    assert any(
        entry.time_utc == "2026-11-06T03:00:00Z" and "Revert" in entry.event
        for entry in sre.incident.timeline
    )


def test_slo_table_reports_met_at_risk_and_breached_in_order(web: WebFake, tmp_path: Path) -> None:
    slo_dir = tmp_path / "slos"
    _write_slo_spec(
        slo_dir,
        filename="01-met.yaml",
        service="alpha",
        name="met-slo",
        objective=99.0,
        error_metric="m_err",
        total_metric="m_tot",
    )
    _write_slo_spec(
        slo_dir,
        filename="02-risk.yaml",
        service="beta",
        name="risk-slo",
        objective=99.0,
        error_metric="r_err",
        total_metric="r_tot",
    )
    _write_slo_spec(
        slo_dir,
        filename="03-breach.yaml",
        service="gamma",
        name="breach-slo",
        objective=99.0,
        error_metric="b_err",
        total_metric="b_tot",
    )
    end_ts = END.timestamp()

    # 100 events at 0.99 => budget = 1.0:
    # - 0.1 errors => 90% budget left => "met"
    # - 0.8 errors => 20% budget left (0 to 25%) => "at risk"
    # - 1.5 errors => -50% budget left (<0%) => "breached"
    def _answer(
        query: str, _p: dict[str, str]
    ) -> list[tuple[dict[str, str], list[tuple[float, str]]]]:
        mapping = {
            "m_err": "0.1",
            "m_tot": "100",
            "r_err": "0.8",
            "r_tot": "100",
            "b_err": "1.5",
            "b_tot": "100",
        }
        for key, value in mapping.items():
            if key in query and "[1h]" not in query:
                return [({}, [(end_ts, value)])]
        return []

    web.serve(_prom_router(_answer))

    sre = evaluate_sre(
        checkout=tmp_path,
        repo=REPO,
        window=WINDOW,
        prometheus_url=PROM_URL,
        slo_dir=slo_dir,
        commits=[],
        tags=[],
        now=END,
    )

    assert [row.status for row in sre.slos] == ["met", "at risk", "breached"]


def test_an_slo_of_a_spec_with_no_series_is_recorded_as_unmeasured(
    web: WebFake, tmp_path: Path
) -> None:
    """Prometheus with no series names each SLO in `unmeasured_slos`, and gives no table row
    (#12259)."""
    slo_dir = tmp_path / "slos"
    _write_slo_spec(slo_dir, service="service", name="availability")
    web.serve(_prom_router(lambda _query, _params: []))

    sre = evaluate_sre(
        checkout=tmp_path,
        repo=REPO,
        window=WINDOW,
        prometheus_url=PROM_URL,
        slo_dir=slo_dir,
        commits=[],
        tags=[],
        now=END,
    )

    assert sre.slos == []
    assert sre.unmeasured_slos == ["service/availability", "roadmap-service/stage"]
    assert sre.stage_sli is None


def test_an_slo_with_both_series_is_measured_and_has_a_row(web: WebFake, tmp_path: Path) -> None:
    """An error series and a total series with a value give one row and no unmeasured name."""
    slo_dir = tmp_path / "slos"
    _write_slo_spec(slo_dir, service="service", name="availability")
    end_ts = END.timestamp()

    def _answer(
        query: str, _params: dict[str, str]
    ) -> list[tuple[dict[str, str], list[tuple[float, str]]]]:
        if "svc_errors_total" in query and "[1h]" not in query:
            return [({}, [(end_ts, "3")])]
        if "svc_requests_total" in query and "[1h]" not in query:
            return [({}, [(end_ts, "5")])]
        if "devops_cli_roadmap_stage_total" in query:
            return [({}, [(end_ts, "9" if "staged" in query else "10")])]
        return []

    web.serve(_prom_router(_answer))

    sre = evaluate_sre(
        checkout=tmp_path,
        repo=REPO,
        window=WINDOW,
        prometheus_url=PROM_URL,
        slo_dir=slo_dir,
        commits=[],
        tags=[],
        now=END,
    )

    assert sre.unmeasured_slos == []
    assert [row.slo for row in sre.slos] == ["service/availability", "roadmap-service/stage"]


def test_a_stage_query_with_no_series_is_recorded_as_unmeasured(
    web: WebFake, tmp_path: Path
) -> None:
    """The stage query with no series names `roadmap-service/stage`, and gives no stage row."""
    slo_dir = tmp_path / "slos"
    _write_slo_spec(slo_dir, service="service", name="availability")
    end_ts = END.timestamp()

    def _answer(
        query: str, _params: dict[str, str]
    ) -> list[tuple[dict[str, str], list[tuple[float, str]]]]:
        if "svc_errors_total" in query and "[1h]" not in query:
            return [({}, [(end_ts, "3")])]
        if "svc_requests_total" in query and "[1h]" not in query:
            return [({}, [(end_ts, "5")])]
        return []

    web.serve(_prom_router(_answer))

    sre = evaluate_sre(
        checkout=tmp_path,
        repo=REPO,
        window=WINDOW,
        prometheus_url=PROM_URL,
        slo_dir=slo_dir,
        commits=[],
        tags=[],
        now=END,
    )

    assert sre.unmeasured_slos == ["roadmap-service/stage"]
    assert sre.stage_sli is None
    assert [row.slo for row in sre.slos] == ["service/availability"]


def _assert_all_numbers_have_queries(node: Any, path: str = "sre") -> None:
    if isinstance(node, dict):
        for key, value in node.items():
            if key in {
                "value",
                "sli",
                "events",
                "bad_events",
                "budget",
                "budget_used",
                "budget_left",
                "burn_rate",
                "max_1h_burn_rate",
            }:
                if isinstance(value, dict):
                    assert "query" in value, f"{path}.{key} missing query key"
                    assert isinstance(value["query"], str), f"{path}.{key} query not str"
                    assert value["query"], f"{path}.{key} empty query"
                elif key == "value":
                    assert "query" in node, f"{path} missing query next to value"
                    assert isinstance(node["query"], str), f"{path} query not str"
                    assert node["query"], f"{path} empty query"
            _assert_all_numbers_have_queries(value, f"{path}.{key}")
    elif isinstance(node, list):
        for index, item in enumerate(node):
            _assert_all_numbers_have_queries(item, f"{path}[{index}]")


def test_every_sre_number_names_query_and_timeline_sorts_four_sources_in_utc(
    web: WebFake, tmp_path: Path
) -> None:
    slo_dir = tmp_path / "slos"
    _write_slo_spec(slo_dir, objective=99.0)
    end_ts = END.timestamp()
    t1 = (START + timedelta(days=1)).timestamp()
    alert_ts = (START + timedelta(days=1, hours=2)).timestamp()

    def _handle(request: httpx2.Request) -> httpx2.Response:
        if request.url.path == "/loki/api/v1/query_range":
            error_ns = str(int((START + timedelta(days=4, hours=6)).timestamp() * 1_000_000_000))
            return httpx2.Response(
                200,
                json={
                    "status": "success",
                    "data": {
                        "resultType": "streams",
                        "result": [
                            {
                                "stream": {
                                    "namespace": "devops",
                                    "container": "service",
                                },
                                "values": [[error_ns, "ERROR job failed with exit code 1"]],
                            }
                        ],
                    },
                },
            )
        params = {k: v[0] for k, v in parse_qs(request.url.query.decode()).items()}
        query = params.get("query", "")
        if "ALERTS" in query:
            return _matrix(
                [
                    (
                        {"alertname": "ServiceBurn", "severity": "critical"},
                        [(alert_ts + i * 300, "1") for i in range(6)],
                    )
                ]
            )
        if "[1h]" in query:
            if "svc_errors_total" in query:
                return _matrix([({}, [(t1, "4.0")])])
            if "svc_requests_total" in query:
                return _matrix([({}, [(t1, "20")])])
        if "svc_errors_total" in query:
            return _matrix([({}, [(end_ts, "0.6")])])
        if "svc_requests_total" in query:
            return _matrix([({}, [(end_ts, "100")])])
        return _matrix([])

    web.serve(_handle)

    commits = [
        Commit(
            sha="2" * 40,
            time=START + timedelta(days=3, hours=4),
            subject="fix(k8s): bump service memory limit (#7110)",
            changes=(FileChange("k8s/devops/service/deployment.yaml", 2, 1),),
        ),
        Commit(
            sha="3" * 40,
            time=START + timedelta(days=5, hours=1),
            subject='Revert "fix(k8s): bad threshold (#7111)"',
            changes=(FileChange("src/devops_cli/config/defaults.py", 1, 1),),
        ),
    ]
    tags = [Tag(name="v1.2.3", created=START + timedelta(days=2, hours=8))]

    sre = evaluate_sre(
        checkout=tmp_path,
        repo=REPO,
        window=WINDOW,
        prometheus_url=PROM_URL,
        loki_url=LOKI_URL,
        namespaces=ProjectNamespaces(names=("devops",)),
        slo_dir=slo_dir,
        commits=commits,
        tags=tags,
        now=END,
    )

    assert sre.incident is not None
    times = [entry.time_utc for entry in sre.incident.timeline]
    assert times == sorted(times)
    sources = {entry.source for entry in sre.incident.timeline}
    assert {"alert", "release", "k8s_commit", "error_log"} <= sources
    assert sre.incident.action_items
    assert all(
        item.issue.startswith("#") or item.issue.startswith("candidate:") or "http" in item.issue
        for item in sre.incident.action_items
    )

    data = ReviewData(repo=REPO, window=WINDOW, facts=[], sre=sre)
    out_file = write_review(data, tmp_path)
    payload = json.loads(out_file.read_text(encoding="utf-8"))
    _assert_all_numbers_have_queries(payload["sre"])
    rendered = render_review(data, out_file)
    assert "SLO" in rendered
    assert "Incident" in rendered


def test_seven_day_stage_sli_equals_0_372_from_query_range(web: WebFake, tmp_path: Path) -> None:
    slo_dir = tmp_path / "slos"
    end_ts = END.timestamp()

    # 372 good / 1000 total => 0.372
    def _answer(
        query: str, _p: dict[str, str]
    ) -> list[tuple[dict[str, str], list[tuple[float, str]]]]:
        if "devops_cli_roadmap_stage_total" in query:
            if "staged|needs_split" in query:
                return [({}, [(end_ts, "372")])]
            return [({}, [(end_ts, "1000")])]
        return []

    web.serve(_prom_router(_answer))

    sre = evaluate_sre(
        checkout=tmp_path,
        repo=REPO,
        window=WINDOW,
        prometheus_url=PROM_URL,
        slo_dir=slo_dir,
        commits=[],
        tags=[],
        now=END,
    )

    stage_rows = [row for row in sre.slos if "stage" in row.slo]
    assert len(stage_rows) == 1
    assert stage_rows[0].sli is not None
    assert stage_rows[0].sli.value == pytest.approx(0.372)
    assert sre.stage_sli is not None
    assert sre.stage_sli.value == pytest.approx(0.372)


# One metric of each group of queries that select one repository: the SLO, the stage and the signals.
_SCOPED = (
    "svc_requests_total",
    "devops_cli_roadmap_stage_total",
    "devops_cli_roadmap_row_seconds",
    "devops_cli_service_jobs_total",
)


def _golden_signal_prom_answer(
    query: str, end_ts: float
) -> list[tuple[dict[str, str], list[tuple[float, str]]]]:
    table: tuple[tuple[tuple[str, ...], str], ...] = (
        (("devops_cli_roadmap_row_seconds_count",), "50"),
        (("histogram_quantile(0.5",), "0.25"),
        (("histogram_quantile(0.95",), "1.10"),
        (("rate(devops_cli_service_jobs_total",), "0.42"),
        (('result="error"',), "0.01"),
        (("container_memory_working_set_bytes", "resource_limits"), "0.5"),
        (("container_memory_working_set_bytes",), str(256 * 1024 * 1024)),
        (('resource="memory"', "resource_requests"), str(256 * 1024 * 1024)),
        (('resource="memory"', "resource_limits"), str(512 * 1024 * 1024)),
        (("container_cpu_usage_seconds_total",), "0.25"),
        (('resource="cpu"', "resource_requests"), "0.25"),
        (('resource="cpu"', "resource_limits"), "1.0"),
    )
    for needles, value in table:
        if all(needle in query for needle in needles):
            return [({}, [(end_ts, value)])]
    return []


def test_each_metric_query_of_the_review_names_the_repository_by_its_key(
    web: WebFake, tmp_path: Path
) -> None:
    """The `repo` label of a metric is the casefolded name (ADR 0022), so a review of a repository
    whose spelling has capitals finds its series, and leaves out the series of another (#11826)."""
    slo_dir = tmp_path / "slos"
    _write_slo_spec(slo_dir, objective=99.0, total_metric='svc_requests_total{repo="{repo}"}')
    end_ts = END.timestamp()
    sent: list[str] = []

    def _answer(
        query: str, _params: dict[str, str]
    ) -> list[tuple[dict[str, str], list[tuple[float, str]]]]:
        sent.append(query)
        return [
            ({"repo": "example-org/app"}, [(end_ts, "5")]),
            ({"repo": "example-org/other"}, [(end_ts, "90")]),
        ]

    web.serve(_prom_router(_answer))

    sre = evaluate_sre(
        checkout=tmp_path,
        repo="Example-Org/App",
        window=WINDOW,
        prometheus_url=PROM_URL,
        slo_dir=slo_dir,
        now=END,
    )

    scoped = [query for query in sent if 'repo="' in query]
    assert {name for name in _SCOPED if any(name in query for query in scoped)} == set(_SCOPED)
    assert [query for query in scoped if 'repo="example-org/app"' not in query] == []
    assert [slo.events.value for slo in sre.slos] == [5.0, 5.0]


def test_golden_signals_and_capacity_appear_in_data_json_with_units_and_headroom(
    web: WebFake, tmp_path: Path
) -> None:
    """`data.json` holds golden signals in order latency/traffic/errors/saturation with DESIGN
    C12(d) units, latency C9 guard, and capacity use/request/limit + text headroom (#7350)."""
    end_ts = END.timestamp()
    web.serve(_prom_router(lambda query, _params: _golden_signal_prom_answer(query, end_ts)))

    sre = evaluate_sre(
        checkout=tmp_path,
        repo=REPO,
        window=WINDOW,
        prometheus_url=PROM_URL,
        namespaces=ProjectNamespaces(names=("devops",)),
        slo_dir=tmp_path / "no-slos",
        now=END,
    )

    assert [(g.signal, g.unit, g.source) for g in sre.golden_signals] == [
        ("latency", "s", "prometheus"),
        ("traffic", "reqps", "prometheus"),
        ("errors", "percentunit", "prometheus"),
        ("saturation", "percentunit", "prometheus"),
    ]
    latency = sre.golden_signals[0].latency
    assert latency is not None
    assert latency.n == 50
    assert latency.p50 is not None
    assert latency.p95 is not None
    assert latency.p99 is None
    assert "low sample" in latency.p99_reason

    assert [c.resource for c in sre.capacity] == ["memory", "cpu"]
    mem = sre.capacity[0]
    assert mem.use is not None
    assert mem.request is not None
    assert mem.limit is not None
    assert "50.0% headroom" in mem.headroom
    assert mem.source == "prometheus"

    data = ReviewData(repo=REPO, window=WINDOW, facts=[], sre=sre)
    out = write_review(data, tmp_path)
    loaded = json.loads(out.read_text(encoding="utf-8"))
    assert [g["signal"] for g in loaded["sre"]["golden_signals"]] == [
        "latency",
        "traffic",
        "errors",
        "saturation",
    ]


def test_silences_endpoint_only_full_match_suppresses_and_partial_match_triggers(
    web: WebFake, tmp_path: Path
) -> None:
    """Project review calls only `GET /api/v2/silences` (via shared `fetch_alertmanager_silences`),
    suppresses fully silenced runs with the silence ID recorded, and keeps partial runs >= 30 min (#7350)."""
    am_url = "http://alertmanager.example.com:9093"
    base_ts = START.timestamp() + 3600.0
    # 60-minute firing run: 12 samples at 5-minute intervals => [base_ts, base_ts + 3600]
    firing_samples = [(base_ts + i * 300.0, "1") for i in range(12)]
    am_paths: list[str] = []

    full_silence = {
        "id": "sil-full-1",
        "status": {"state": "expired"},
        "startsAt": datetime.fromtimestamp(base_ts - 60.0, UTC).isoformat(),
        "endsAt": datetime.fromtimestamp(base_ts + 3660.0, UTC).isoformat(),
        "matchers": [
            {"name": "alertname", "value": "FullSilencedAlert", "isRegex": False, "isEqual": True}
        ],
    }
    partial_silence = {
        "id": "sil-part-2",
        "status": {"state": "expired"},
        "startsAt": datetime.fromtimestamp(base_ts, UTC).isoformat(),
        "endsAt": datetime.fromtimestamp(base_ts + 1200.0, UTC).isoformat(),
        "matchers": [
            {
                "name": "alertname",
                "value": "PartialSilencedAlert",
                "isRegex": False,
                "isEqual": True,
            }
        ],
    }

    active_alert = ["FullSilencedAlert"]

    def _router(request: httpx2.Request) -> httpx2.Response:
        if request.url.host == "alertmanager.example.com":
            am_paths.append(request.url.path)
            return httpx2.Response(200, json=[full_silence, partial_silence])
        params = {k: v[0] for k, v in parse_qs(request.url.query.decode()).items()}
        if "ALERTS" in params.get("query", ""):
            return _matrix(
                [
                    ({"alertname": active_alert[0], "severity": "critical"}, firing_samples),
                ]
            )
        return _matrix([])

    web.serve(_router)
    sre_full = evaluate_sre(
        checkout=tmp_path,
        repo=REPO,
        window=WINDOW,
        prometheus_url=PROM_URL,
        alertmanager_url=am_url,
        slo_dir=tmp_path / "no-slos",
        now=END,
    )
    assert am_paths == ["/api/v2/silences"]
    assert sre_full.silences is not None
    assert sre_full.silences.query == "GET /api/v2/silences"
    assert "alertmanager.example.com" not in sre_full.silences.query
    assert sre_full.incident is None
    assert len(sre_full.alerts) == 1
    assert sre_full.alerts[0].silence_ids == ["sil-full-1"]
    assert sre_full.alerts[0].triggered is False

    # Partial silence covers 20 min of 60 min => 40 min uncovered >= 30 min => triggers incident
    active_alert[0] = "PartialSilencedAlert"
    sre_partial = evaluate_sre(
        checkout=tmp_path,
        repo=REPO,
        window=WINDOW,
        prometheus_url=PROM_URL,
        alertmanager_url=am_url,
        slo_dir=tmp_path / "no-slos",
        now=END,
    )
    assert sre_partial.incident is not None
    assert sre_partial.alerts[0].silence_ids == ["sil-part-2"]
    assert sre_partial.alerts[0].uncovered_minutes == pytest.approx(40.0)
    assert sre_partial.alerts[0].triggered is True
    assert sre_partial.incident.timeline[0].time_utc == datetime.fromtimestamp(
        base_ts, UTC
    ).strftime("%Y-%m-%dT%H:%M:%SZ")


def test_unset_alertmanager_url_reports_silence_reason_and_keeps_triggers(
    web: WebFake, tmp_path: Path
) -> None:
    """An unset `roadmap.incident.alertmanager_url` yields a skipped silence fact with reason and
    preserves existing alert triggers (#7350)."""
    base_ts = START.timestamp() + 3600.0
    firing_samples = [(base_ts + i * 300.0, "1") for i in range(8)]

    def _answer(
        query: str, _params: dict[str, str]
    ) -> list[tuple[dict[str, str], list[tuple[float, str]]]]:
        if "ALERTS" in query:
            return [({"alertname": "NodeNotReady", "severity": "critical"}, firing_samples)]
        return []

    web.serve(_prom_router(_answer))
    sre = evaluate_sre(
        checkout=tmp_path,
        repo=REPO,
        window=WINDOW,
        prometheus_url=PROM_URL,
        alertmanager_url=None,
        slo_dir=tmp_path / "no-slos",
        now=END,
    )
    assert sre.silences is not None
    assert sre.silences.status.value == "skipped"
    assert "alertmanager_url" in sre.silences.reason
    assert sre.incident is not None
    assert sre.incident.timeline[0].time_utc == datetime.fromtimestamp(base_ts, UTC).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )


@pytest.mark.parametrize(
    ("outage", "problem"),
    [
        ("refused", "ConnectError: Connection refused"),
        ("unavailable", "HTTP 503 Service Unavailable"),
    ],
    ids=["refused", "503"],
)
def test_an_alertmanager_that_does_not_answer_records_a_silence_read_error_and_keeps_the_triggers(
    web: WebFake, tmp_path: Path, outage: str, problem: str
) -> None:
    """A refused connection or a 5xx reply of Alertmanager ends the silence read as an `error`
    fact with the one-line reason of `ServiceRequestError`. The review goes on, reads each alert
    with no silence, and sends one request to Alertmanager (#10054, #10172)."""
    am_url = "http://alertmanager.example.com:9093"
    base_ts = START.timestamp() + 3600.0
    firing_samples = [(base_ts + i * 300.0, "1") for i in range(8)]

    def _answer(
        query: str, _params: dict[str, str]
    ) -> list[tuple[dict[str, str], list[tuple[float, str]]]]:
        if "ALERTS" in query:
            return [({"alertname": "NodeNotReady", "severity": "critical"}, firing_samples)]
        return []

    def _alertmanager(request: httpx2.Request) -> httpx2.Response | None:
        if request.url.host != "alertmanager.example.com":
            return None
        if outage == "refused":
            raise httpx2.ConnectError("Connection refused", request=request)
        return httpx2.Response(503)

    web.serve(_alertmanager)
    web.serve(_prom_router(_answer))

    sre = evaluate_sre(
        checkout=tmp_path,
        repo=REPO,
        window=WINDOW,
        prometheus_url=PROM_URL,
        alertmanager_url=am_url,
        slo_dir=tmp_path / "no-slos",
        now=END,
    )

    assert sre.silences is not None
    assert sre.silences.status is FactStatus.ERROR
    assert sre.silences.reason.startswith(
        f"Alertmanager failed after 1 attempt in 0.0 s: {problem}"
    )
    assert [r.url.path for r in web.sent if r.url.host == "alertmanager.example.com"] == [
        "/api/v2/silences"
    ]
    assert [alert.triggered for alert in sre.alerts] == [True]
    assert sre.alerts[0].silence_ids == []
    assert sre.incident is not None


def test_toil_weekly_columns_missing_reasons_and_estimated_hours() -> None:
    """Weekly toil tracks 3 categories + Other with sources, missing reasons (never 0),
    zero baseline, and estimated hours when `toil_minutes` is configured (#7350)."""
    from devops_cli.roadmap.project_review.sre_signals import evaluate_toil

    two_week_window = ReviewWindow(
        kind=WindowKind.PERIOD,
        id="2026-10-28..2026-11-11",
        base_sha="a" * 40,
        head_sha="b" * 40,
        start=START - timedelta(days=7),
        end=END,
        previous_id=None,
    )
    listing_items = [
        {
            "number": 10,
            "pull_request": False,
            "closed_at": (START - timedelta(days=2)).isoformat(),
            "pending_person_count": 2,
        },
        {
            "number": 11,
            "pull_request": False,
            "closed_at": (END - timedelta(days=1)).isoformat(),
            "pending_person_count": 3,
        },
    ]
    retry_times = [START - timedelta(days=1), END - timedelta(hours=2), END - timedelta(hours=1)]

    # Unset toil_minutes -> hours give reason, never 0
    unset = evaluate_toil(
        window=two_week_window,
        toil_minutes=None,
        inbox_waiting_count=4,
        listing_items=listing_items,
        retry_comment_times=retry_times,
    )
    assert len(unset.weeks) == 2
    assert "toil_minutes" in unset.hours_reason
    w0, _w1 = unset.weeks
    assert w0.baseline == 0.0
    assert w0.total_hours is None
    assert "toil_minutes" in w0.hours_reason
    w0_cats = {c.category: c for c in w0.categories}
    assert w0_cats["waiting_items"].count is None
    assert "history" in w0_cats["waiting_items"].reason
    assert w0_cats["hand_steps"].count == 2
    assert w0_cats["retry_commands"].count == 1
    assert w0_cats["other"].count is None
    assert w0_cats["other"].reason != ""

    # Set toil_minutes = 15 -> estimated hours with labeled totals
    with_minutes = evaluate_toil(
        window=two_week_window,
        toil_minutes=15.0,
        inbox_waiting_count=4,
        listing_items=listing_items,
        retry_comment_times=retry_times,
    )
    w1_est = with_minutes.weeks[1]
    assert w1_est.baseline == 0.0
    assert "Estimate" in w1_est.estimate_label
    # 4 waiting + 3 hand_steps + 2 retries = 9 steps * 15 min = 135 min = 2.25 h
    assert w1_est.total_hours == pytest.approx(2.25)
    assert "2.25 h" in w1_est.total_label
    w1_cats = {c.category: c for c in w1_est.categories}
    assert w1_cats["waiting_items"].hours == pytest.approx(1.0)
    assert w1_cats["hand_steps"].hours == pytest.approx(0.75)
    assert w1_cats["retry_commands"].hours == pytest.approx(0.5)
    assert w1_cats["other"].hours is None
    assert w1_cats["other"].reason != ""


def test_incident_job_and_project_review_share_silence_read_function() -> None:
    """Incident job and project review both call `fetch_alertmanager_silences` (#7350)."""
    from devops_cli.roadmap import incident
    from devops_cli.roadmap.project_review import sre

    assert sre.fetch_alertmanager_silences is incident.fetch_alertmanager_silences


def _revert() -> Commit:
    """A revert commit on main: a trigger of the incident section."""
    return Commit(
        sha="1" * 40,
        time=START + timedelta(days=2, hours=3),
        subject='Revert "feat(roadmap): change scheduler (#7100)"',
        changes=(FileChange("src/devops_cli/roadmap/run.py", 1, 5),),
    )


def _loki_streams(_request: httpx2.Request) -> httpx2.Response:
    return httpx2.Response(
        200, json={"status": "success", "data": {"resultType": "streams", "result": []}}
    )


def test_the_error_timeline_reads_only_the_namespaces_of_the_review(
    web: WebFake, tmp_path: Path
) -> None:
    """The SRE section reads the error lines of the namespaces of the review, not of every
    namespace (#10852)."""
    web.serve(_loki_streams)

    evaluate_sre(
        checkout=tmp_path,
        repo=REPO,
        window=WINDOW,
        loki_url=LOKI_URL,
        namespaces=ProjectNamespaces(names=("devops", "llm")),
        slo_dir=tmp_path / "no-slos",
        commits=[_revert()],
        now=END,
    )

    [sent] = [request for request in web.sent if request.url.path == "/loki/api/v1/query_range"]
    assert sent.url.params["query"] == '{namespace=~"devops|llm"} |~ "(?i)error"'


@pytest.mark.parametrize(
    ("namespaces", "reason"),
    [
        (ProjectNamespaces(reason="No namespace carries the labels."), "No namespace carries"),
        (ProjectNamespaces(error="The read failed: 503."), "The read failed: 503."),
        (
            ProjectNamespaces(),
            MESSAGES.roadmap.review_no_namespace.format(repo=REPO),
        ),
    ],
)
def test_no_namespace_skips_the_error_log_read_with_a_reason(
    web: WebFake, tmp_path: Path, namespaces: ProjectNamespaces, reason: str
) -> None:
    web.serve(_loki_streams)

    sre = evaluate_sre(
        checkout=tmp_path,
        repo=REPO,
        window=WINDOW,
        loki_url=LOKI_URL,
        namespaces=namespaces,
        slo_dir=tmp_path / "no-slos",
        commits=[_revert()],
        now=END,
    )

    assert sre.incident is not None
    assert [request.url.path for request in web.sent] == []
    assert sre.incident.error_log_reason is not None
    assert reason in sre.incident.error_log_reason
    assert [e for e in sre.incident.timeline if e.source == "error_log"] == []


def test_service_capacity_and_saturation_read_the_namespaces_of_the_review(
    web: WebFake, tmp_path: Path
) -> None:
    """The Service facts of the SRE section read the namespaces of the review, as the catalog
    copies of these facts do (#10853)."""
    end_ts = END.timestamp()
    web.serve(_prom_router(lambda query, _params: _golden_signal_prom_answer(query, end_ts)))

    sre = evaluate_sre(
        checkout=tmp_path,
        repo=REPO,
        window=WINDOW,
        prometheus_url=PROM_URL,
        namespaces=ProjectNamespaces(names=("devops",)),
        slo_dir=tmp_path / "no-slos",
        now=END,
    )

    saturation = sre.golden_signals[3]
    queries = [
        saturation.query,
        *(
            number.query
            for fact in sre.capacity
            for number in (fact.use, fact.request, fact.limit)
            if number is not None
        ),
    ]
    assert len(queries) == 7
    assert all('namespace=~"devops"' in query for query in queries)
    assert [query for query in queries if 'namespace="devops"' in query] == []


def test_with_no_namespace_the_service_capacity_sends_no_read(web: WebFake, tmp_path: Path) -> None:
    end_ts = END.timestamp()
    web.serve(_prom_router(lambda query, _params: _golden_signal_prom_answer(query, end_ts)))
    reason = "No namespace carries the labels."

    sre = evaluate_sre(
        checkout=tmp_path,
        repo=REPO,
        window=WINDOW,
        prometheus_url=PROM_URL,
        namespaces=ProjectNamespaces(reason=reason),
        slo_dir=tmp_path / "no-slos",
        now=END,
    )

    sent = [request.url.params.get("query", "") for request in web.sent]
    saturation = sre.golden_signals[3]
    assert sre.capacity == []
    assert [query for query in sent if "kube_pod_container_resource" in query] == []
    assert [query for query in sent if "container_cpu_usage_seconds_total" in query] == []
    assert (saturation.signal, saturation.value, saturation.reason) == ("saturation", None, reason)
    # The query of the fact shows the placeholder, not a matcher that matches no namespace label.
    assert 'namespace=~""' not in saturation.query
    assert MESSAGES.roadmap.review_placeholders["namespaces"] in saturation.query


def _incident(**fields: Any) -> dict[str, Any]:
    return {
        "summary": "Reliability threshold breached: Revert commit on main: x.",
        "triggers": ["Revert commit on main: x"],
        "impact": {},
        "root_cause": "Revert commit on main: x",
        **fields,
    }


def test_an_incident_with_no_error_log_reason_loads_and_a_reason_shows_once(
    tmp_path: Path,
) -> None:
    """A `data.json` from before #10852 has no `error_log_reason`, and still loads."""
    from devops_cli.roadmap.project_review.data import IncidentSection, SreReview
    from devops_cli.roadmap.project_review.page import render_review_page

    old = IncidentSection.model_validate(_incident())
    reason = "No namespace carries the labels of the repository."
    new = IncidentSection.model_validate(_incident(error_log_reason=reason))
    data = ReviewData(repo=REPO, window=WINDOW, facts=[], sre=SreReview(incident=new))

    text = render_review(data, tmp_path / "data.json")
    page = render_review_page(data)

    assert old.error_log_reason is None
    assert (text.count(reason), page.count(reason)) == (1, 1)
