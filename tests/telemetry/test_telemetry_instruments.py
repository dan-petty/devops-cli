"""Review, findings and AI spend metrics reach Prometheus (#564).

The dashboards queried review and findings metrics nothing emitted, and AI spend metrics that
only `devops server` exposed, which nothing scraped. Every metric was also sent as a gauge from a
short-lived process, so counters and histograms could not accumulate. Counters and histograms are
now deltas that the collector adds up.
"""

from __future__ import annotations

import contextlib
import json
import re
import sqlite3
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any, Final

import pytest
import yaml

from devops_cli.ai.client import LLMClient, LLMResponse
from devops_cli.ai.response_cache import get_llm_response_cache
from devops_cli.ai.review.runner import record_review_metrics
from devops_cli.ai.review_schema import Finding, ReviewResult
from devops_cli.ai.spend.ledger import SpendLedger, track_request_spend
from devops_cli.ai.spend.pricing import get_pricing_registry
from devops_cli.config.constants import (
    CONST_SERVICE_METRIC_BUDGET_LIMIT,
    CONST_SERVICE_METRIC_BUDGET_SPENT,
    CONST_SERVICE_METRIC_FIX_CHECKS_JOBS,
    CONST_SERVICE_METRIC_IMPLEMENT_CONSECUTIVE_FAILURES,
    CONST_SERVICE_METRIC_IMPLEMENT_FAILURES,
    CONST_SERVICE_METRIC_IMPLEMENT_JOBS,
    CONST_SERVICE_METRIC_IMPLEMENT_REPAIR_ROUNDS,
    CONST_SERVICE_METRIC_IMPLEMENT_TOKENS,
    CONST_SERVICE_METRIC_JOB_RETRY_AFTER_SECONDS,
    CONST_SERVICE_METRIC_JOB_SUSPENDED,
    CONST_SERVICE_METRIC_JOBS,
    CONST_SERVICE_METRIC_ROADMAP_ITEMS_CLOSED,
    CONST_SERVICE_METRIC_STAGE_JOBS,
    CONST_SERVICE_METRIC_TRIGGERS,
    CONST_SERVICE_METRIC_WEBHOOK_DELIVERIES,
    CONST_SERVICE_METRIC_WEBHOOK_DELIVERY_FAILURES,
)
from devops_cli.config.settings import AIConfig
from devops_cli.models.ai import ChatMessage
from devops_cli.prometheus.slo_specs import SLO_RECORD_NAMES
from devops_cli.telemetry import instruments as instruments_module
from devops_cli.telemetry import tracer as tracer_module
from devops_cli.telemetry.exporter import OtlpSignal
from devops_cli.telemetry.instruments import (
    BRAIN_TASK_LAST_SUCCESS_TIMESTAMP_SECONDS,
    INSTRUMENTS,
    PROJECT_ITEM_LABELS,
    PROJECT_ITEMS,
    REVIEW_DURATION,
    UPSTREAM_SERVICE_STATUS,
    InstrumentKind,
    backend_name,
    emit,
    sent_series,
)
from devops_cli.telemetry.tracer import OTelTelemetryClient
from tests.support.fakes.keyring import FakeKeyring
from tests.support.fakes.otlp import FakeCollector, plain_attributes
from tests.support.paths import REPO_ROOT
from tests.support.waits import THREAD_HANDOFF_BOUND_SECONDS, wait_until

# The product dashboards of devops-cli (#5292).
DASHBOARDS = REPO_ROOT / "k8s" / "devops" / "dashboards"
SERIES_NAME = re.compile(r"\bdevops_cli_[a-z0-9_]+")
REGISTRY_COUNTS: Final[tuple[tuple[str, str, str], ...]] = (
    ("table", "INSTRUMENTS", "src/devops_cli/telemetry/instruments.py"),
    ("prefix", "devops_cli_", "src/devops_cli/telemetry/instruments.py"),
)
# The series of the Service, which Prometheus scrapes from its /metrics route (#2479). The identity
# counter starts at zero for the identity of the App (#9153). Its panel reads the value, as its
# alert does, so the test takes it as a gauge.
SERVICE_SERIES: dict[str, InstrumentKind] = {
    CONST_SERVICE_METRIC_BUDGET_LIMIT: InstrumentKind.GAUGE,
    CONST_SERVICE_METRIC_BUDGET_SPENT: InstrumentKind.GAUGE,
    CONST_SERVICE_METRIC_IMPLEMENT_CONSECUTIVE_FAILURES: InstrumentKind.GAUGE,
    CONST_SERVICE_METRIC_IMPLEMENT_FAILURES: InstrumentKind.COUNTER,
    CONST_SERVICE_METRIC_IMPLEMENT_JOBS: InstrumentKind.COUNTER,
    CONST_SERVICE_METRIC_IMPLEMENT_REPAIR_ROUNDS: InstrumentKind.COUNTER,
    CONST_SERVICE_METRIC_IMPLEMENT_TOKENS: InstrumentKind.COUNTER,
    CONST_SERVICE_METRIC_JOB_RETRY_AFTER_SECONDS: InstrumentKind.GAUGE,
    CONST_SERVICE_METRIC_JOB_SUSPENDED: InstrumentKind.GAUGE,
    CONST_SERVICE_METRIC_JOBS: InstrumentKind.COUNTER,
    CONST_SERVICE_METRIC_ROADMAP_ITEMS_CLOSED: InstrumentKind.COUNTER,
    CONST_SERVICE_METRIC_STAGE_JOBS: InstrumentKind.COUNTER,
    CONST_SERVICE_METRIC_FIX_CHECKS_JOBS: InstrumentKind.COUNTER,
    CONST_SERVICE_METRIC_TRIGGERS: InstrumentKind.COUNTER,
    CONST_SERVICE_METRIC_WEBHOOK_DELIVERIES: InstrumentKind.COUNTER,
    CONST_SERVICE_METRIC_WEBHOOK_DELIVERY_FAILURES: InstrumentKind.GAUGE,
}
SENT_SERIES = sent_series()


def _queries(dashboard: Path) -> list[str]:
    found: list[str] = []

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            ds = node.get("datasource")
            if isinstance(ds, dict) and ds.get("type") == "loki":
                return
            if node.get("type") == "logs":
                return
            if "expr" in node:
                found.append(node["expr"])
            # Annotation queries draw events, such as syncs and alerts: they are not panel
            # queries (#5261).
            for key, value in node.items():
                if key != "annotations":
                    walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(json.loads(dashboard.read_text(encoding="utf-8")))
    return found


_PURE_DEVOPS_CLI_DASHBOARDS: frozenset[str] = frozenset(
    {
        "ai-spend.json",
        "devops-ai-rag.json",
        "devops-cli.json",
        "project-brain.json",
        "project-metrics.json",
        "roadmap-pipeline.json",
        "roadmap-service-telemetry.json",
    }
)


def _devops_cli_dashboards() -> list[Path]:
    """The shipped dashboards dedicated to devops-cli metrics: each one of the product folder."""
    return [
        dashboard
        for dashboard in sorted(DASHBOARDS.glob("*.json"))
        if dashboard.name in _PURE_DEVOPS_CLI_DASHBOARDS
    ]


# These dashboards also read the gateway's request and spend series (#1668, #4578).
_GATEWAY_SERIES_DASHBOARDS: frozenset[str] = frozenset(
    {"ai-spend.json", "devops-ai-rag.json", "roadmap-pipeline.json"}
)
GATEWAY_SERIES_NAME = re.compile(r"\blitellm_[a-z0-9_]+")
# The pipeline dashboard also reads the SLO series that the Sloth rule groups record (#5918).
_SLO_SERIES_DASHBOARDS: frozenset[str] = frozenset({"roadmap-pipeline.json"})
SLO_SERIES_NAME = re.compile(r"\bslo:[a-z_]+:[a-z0-9_]+")
# The service telemetry dashboard also reads recorded series of `roadmap-job-grades` (#5919).
_JOB_GRADE_SERIES_DASHBOARDS: frozenset[str] = frozenset({"roadmap-service-telemetry.json"})
JOB_GRADE_SERIES_NAME = re.compile(r"\bdevops_cli:job_[a-z0-9_]+:[a-z0-9_]+")
# These dashboards also read Argo Workflows and kube-state-metrics series (#8374-#8376, #8886).
_CLUSTER_WORKFLOW_SERIES_DASHBOARDS: frozenset[str] = frozenset(
    {"roadmap-pipeline.json", "roadmap-service-telemetry.json"}
)
CLUSTER_WORKFLOW_SERIES_NAME = re.compile(r"\b(?:argo_workflows_|kube_pod_)[a-z0-9_]+")
# The project brain dashboard also reads Valkey exporter series (#4699).
_VALKEY_SERIES_DASHBOARDS: frozenset[str] = frozenset({"project-brain.json"})
VALKEY_SERIES_NAME = re.compile(r"\bredis_[a-z0-9_]+")
# A reference line, such as a limit, is a constant query (docs/DESIGN.md C14).
REFERENCE_LINE = re.compile(r"vector\(\s*[0-9.]+\s*\)")


def _job_grade_record_names() -> frozenset[str]:
    rules_doc = yaml.safe_load(
        (REPO_ROOT / "k8s" / "devops" / "monitoring" / "prometheus-rules-values.yaml").read_text(
            encoding="utf-8"
        )
    )
    rules_file = rules_doc["serverFiles"]["devops_cli_alerting_rules.yml"]
    groups = rules_file["groups"]
    return frozenset(
        rule["record"]
        for group in groups
        if group.get("name") == "roadmap-job-grades"
        for rule in group.get("rules", ())
        if "record" in rule
    )


JOB_GRADE_RECORD_NAMES = _job_grade_record_names()


@pytest.mark.parametrize("dashboard", _devops_cli_dashboards(), ids=lambda path: path.name)
def test_every_dashboard_query_names_a_metric_devops_cli_sends(dashboard: Path) -> None:
    """Verify each query reads a counter or histogram series devops-cli sends over OTLP, a series
    that the Service gives on its /metrics route, or, on the AI spend dashboard, a series of the
    gateway. A constant reference line, such as a limit, reads no series."""
    queries = _queries(dashboard)
    reads_gateway = dashboard.name in _GATEWAY_SERIES_DASHBOARDS
    reads_slo = dashboard.name in _SLO_SERIES_DASHBOARDS
    reads_job_grades = dashboard.name in _JOB_GRADE_SERIES_DASHBOARDS
    reads_cluster_workflows = dashboard.name in _CLUSTER_WORKFLOW_SERIES_DASHBOARDS
    reads_valkey = dashboard.name in _VALKEY_SERIES_DASHBOARDS

    unsent = {name for query in queries for name in SERIES_NAME.findall(query)} - SENT_SERIES
    unnamed = [
        q
        for q in queries
        if not SERIES_NAME.search(q)
        and not REFERENCE_LINE.fullmatch(q.strip())
        and not (reads_gateway and GATEWAY_SERIES_NAME.search(q))
        and not (reads_slo and SLO_SERIES_NAME.search(q))
        and not (reads_job_grades and JOB_GRADE_SERIES_NAME.search(q))
        and not (reads_cluster_workflows and CLUSTER_WORKFLOW_SERIES_NAME.search(q))
        and not (reads_valkey and VALKEY_SERIES_NAME.search(q))
    ]
    slo_read = {name for query in queries for name in SLO_SERIES_NAME.findall(query)}
    grade_read = {name for query in queries for name in JOB_GRADE_SERIES_NAME.findall(query)}
    unrecorded = (slo_read - set(SLO_RECORD_NAMES) if reads_slo else slo_read) | (
        grade_read - JOB_GRADE_RECORD_NAMES if reads_job_grades else grade_read
    )

    assert (len(queries) > 0, sorted(unsent), unnamed, sorted(unrecorded)) == (True, [], [], [])


def test_a_counter_name_ends_in_total_and_no_other_name_does() -> None:
    """Prometheus keeps the `_total` suffix for counters, so a gauge that carries it reads as a
    counter to each consumer (#974)."""
    misnamed = [
        instrument.name
        for instrument in INSTRUMENTS
        if (instrument.kind is InstrumentKind.COUNTER) != instrument.name.endswith("_total")
    ]
    assert misnamed == []


def test_all_dashboards_referencing_devops_cli_metrics_name_sent_series() -> None:
    """Verify any dashboard in the repo that queries a devops_cli_* metric names a valid sent series."""
    for dashboard in sorted(DASHBOARDS.glob("*.json")):
        queries = _queries(dashboard)
        unsent = {name for query in queries for name in SERIES_NAME.findall(query)} - SENT_SERIES
        assert unsent == set(), f"{dashboard.name} queries unsent devops-cli metrics: {unsent}"


SRC = REPO_ROOT / "src" / "devops_cli"


def test_each_project_instrument_names_the_repo_label() -> None:
    """Each project gauge carries the repository of its report as `repo`, so the description
    that the dashboards read names it, and the items gauge also names its own labels (#4690)."""
    project = [
        i
        for i in INSTRUMENTS
        if i.name.startswith("devops_cli_project_")
        and not i.name.startswith("devops_cli_project_review_")
    ]
    unnamed = [i.name for i in project if not re.search(r"\brepo\b", i.description)]
    items_labels = [
        label for label in PROJECT_ITEM_LABELS if label not in PROJECT_ITEMS.description
    ]

    assert (len(project), unnamed, items_labels) == (10, [], [])


ROADMAP_AGE_GAUGE_NAMES = (
    "devops_cli_roadmap_item_age_seconds",
    "devops_cli_roadmap_oldest_item_number",
    "devops_cli_roadmap_claim_age_seconds",
)


def test_the_roadmap_age_gauges_are_declared_gauges_with_their_units_and_labels() -> None:
    """The gauges of the age of the oldest roadmap item, of its number and of the oldest claim
    (#2919, #5495) are gauges in INSTRUMENTS. The item age and the claim age carry the unit `s`. The
    item gauges take the labels `repo` and `phase`, and their descriptions name them."""
    declared = {instrument.name: instrument for instrument in INSTRUMENTS}
    assert [name for name in ROADMAP_AGE_GAUGE_NAMES if name not in declared] == []

    item_age, oldest_item, claim_age = (declared[name] for name in ROADMAP_AGE_GAUGE_NAMES)
    assert [item_age.kind, oldest_item.kind, claim_age.kind] == [InstrumentKind.GAUGE] * 3
    assert [item_age.unit, oldest_item.unit, claim_age.unit] == ["s", "1", "s"]
    labels = tuple(getattr(instruments_module, "ROADMAP_AGE_LABELS", ()))
    assert labels == ("repo", "phase")
    items_gauge = declared["devops_cli_roadmap_items"]
    stalled_gauge = declared["devops_cli_roadmap_stalled_items"]
    assert [items_gauge.kind, stalled_gauge.kind] == [InstrumentKind.GAUGE, InstrumentKind.GAUGE]
    assert [items_gauge.unit, stalled_gauge.unit] == ["1", "1"]
    assert all(
        label in gauge.description
        for gauge in (item_age, oldest_item, items_gauge, stalled_gauge)
        for label in labels
    )


INBOX_GAUGE_NAME = "devops_cli_roadmap_inbox_items"


def test_the_inbox_gauge_is_a_declared_instrument() -> None:
    """The count of the inbox lines of each kind is a gauge of unit `1` (#2968), labelled by the
    repository and the kind. One repository adds one series for each of its eight counted kinds,
    so seven repositories stay at 56 series."""
    declared = {instrument.name: instrument for instrument in INSTRUMENTS}
    assert INBOX_GAUGE_NAME in declared

    inbox = declared[INBOX_GAUGE_NAME]
    assert (inbox.kind, inbox.unit) == (InstrumentKind.GAUGE, "1")
    assert all(label in inbox.description for label in ("repo", "kind"))
    assert "56 series" in inbox.description


PERSON_CAUSE_INSTRUMENT_NAMES = (
    "devops_cli_roadmap_person_cause_inflow_total",
    "devops_cli_roadmap_person_cause_outflow_total",
    "devops_cli_roadmap_person_cause_age_seconds",
)


def test_person_cause_instruments_are_declared() -> None:
    """Person cause telemetry (#2968): a counter of the items that a typed person cause added, a
    counter of the items it closed, and a gauge of the age of the oldest item it holds, each by
    repository and cause."""
    declared = {instrument.name: instrument for instrument in INSTRUMENTS}
    assert [name for name in PERSON_CAUSE_INSTRUMENT_NAMES if name not in declared] == []

    inflow, outflow, age = (declared[name] for name in PERSON_CAUSE_INSTRUMENT_NAMES)
    assert [inflow.kind, outflow.kind, age.kind] == [
        InstrumentKind.COUNTER,
        InstrumentKind.COUNTER,
        InstrumentKind.GAUGE,
    ]
    assert [inflow.unit, outflow.unit, age.unit] == ["1", "1", "s"]
    assert all(
        label in instrument.description
        for instrument in (inflow, outflow, age)
        for label in ("repo", "cause")
    )


def test_the_alternatives_coverage_instruments_are_declared_with_their_kinds_and_units() -> None:
    """The check of open items for an open tool shows its coverage (#2950): two gauges, the open
    items with no check and the age of the oldest check, and a histogram of the searches of each
    written check."""
    declared = {instrument.name: instrument for instrument in INSTRUMENTS}
    expected = {
        "devops_cli_roadmap_alternatives_unchecked_items": (InstrumentKind.GAUGE, "1"),
        "devops_cli_roadmap_alternatives_oldest_check_age_seconds": (InstrumentKind.GAUGE, "s"),
        "devops_cli_roadmap_alternatives_searches": (InstrumentKind.HISTOGRAM, "1"),
    }

    assert {
        name: (declared[name].kind, declared[name].unit) for name in expected if name in declared
    } == expected


def test_the_roadmap_tool_instruments_are_declared_with_their_kinds_and_units() -> None:
    """The five instruments of the tool calls of the stage planner (#3240, #3241): three counters,
    and two histograms that count characters and calls."""
    declared = {instrument.name: instrument for instrument in INSTRUMENTS}
    expected = {
        "devops_cli_roadmap_tool_calls_total": (InstrumentKind.COUNTER, "1"),
        "devops_cli_roadmap_tool_limit_hits_total": (InstrumentKind.COUNTER, "1"),
        "devops_cli_roadmap_tool_cuts_total": (InstrumentKind.COUNTER, "1"),
        "devops_cli_roadmap_shell_calls_total": (InstrumentKind.COUNTER, "1"),
        "devops_cli_roadmap_tool_answer_chars": (InstrumentKind.HISTOGRAM, "{char}"),
        "devops_cli_roadmap_tool_calls_per_run": (InstrumentKind.HISTOGRAM, "{call}"),
    }

    assert {
        name: (declared[name].kind, declared[name].unit) for name in expected if name in declared
    } == expected


def test_the_telemetry_document_lists_each_roadmap_tool_instrument_with_its_kind_and_unit() -> None:
    document = (REPO_ROOT / "docs" / "TELEMETRY.md").read_text(encoding="utf-8")

    rows = [
        f"| `{instrument.name}` | {instrument.kind.value.title()} | `{instrument.unit}` |"
        for instrument in INSTRUMENTS
        if instrument.name.startswith("devops_cli_roadmap_tool_")
    ]
    assert (len(rows), [row for row in rows if row not in document]) == (5, [])


DECISION_POINT_INSTRUMENT_NAMES = (
    "devops_cli_decision_point_duration_seconds",
    "devops_cli_decision_point_failed_total",
)


def test_the_decision_point_duration_and_failed_instruments_are_declared() -> None:
    """The chain times each decision and counts each failed request (#5272): a histogram of the
    duration by point and resolver, and a counter of the failures by point and class. Both are
    declared, both are listed in the telemetry document, and each states the bound of its series."""
    declared = {instrument.name: instrument for instrument in INSTRUMENTS}
    assert [name for name in DECISION_POINT_INSTRUMENT_NAMES if name not in declared] == []

    duration, failed = (declared[name] for name in DECISION_POINT_INSTRUMENT_NAMES)
    assert (duration.kind, duration.unit) == (InstrumentKind.HISTOGRAM, "s")
    assert (failed.kind, failed.unit) == (InstrumentKind.COUNTER, "1")
    assert all(label in duration.description for label in ("point", "resolver"))
    assert all(label in failed.description for label in ("point", "error"))
    assert "3 series" in duration.description
    assert "7 series" in failed.description

    document = (REPO_ROOT / "docs" / "TELEMETRY.md").read_text(encoding="utf-8")
    rows = [
        f"| `{instrument.name}` | {instrument.kind.value.title()} | `{instrument.unit}` |"
        for instrument in (duration, failed)
    ]
    assert [row for row in rows if row not in document] == []


def test_the_brain_cache_counter_names_the_row_and_the_result() -> None:
    """The brain cache counter names the row and the result (#6013)."""
    declared = {instrument.name: instrument for instrument in INSTRUMENTS}
    assert "devops_cli_brain_cache_total" in declared
    counter = declared["devops_cli_brain_cache_total"]
    assert (counter.kind, counter.unit) == (InstrumentKind.COUNTER, "1")
    assert "row" in counter.description
    assert "result" in counter.description
    assert "hit" in counter.description
    assert "miss" in counter.description


def test_the_ai_instrument_texts_name_the_new_labels() -> None:
    """The three AI counters name the label `request_type`, and the answer counter names the
    deployment that answered (`served`), so a reader of the metric page finds them (#9215)."""
    declared = {instrument.name: instrument for instrument in INSTRUMENTS}

    counted = (
        "devops_cli_ai_requests_total",
        "devops_cli_ai_tokens_total",
        "devops_cli_ai_spend_usd_total",
    )
    assert {name: "request_type" in declared[name].description for name in counted} == {
        name: True for name in counted
    }
    assert "call_path" in declared["devops_cli_ai_requests_total"].description
    assert "served" in declared["devops_cli_ai_model_answers_total"].description


def test_counters_are_monotonic_deltas_from_the_workload_not_the_process(
    otlp: FakeCollector, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify a counter is a delta sum whose resource names the workload and no process, so the
    collector adds up every command's deltas into one series per workload. The instance comes
    from the standard variable, and the metric Resource holds no `host.name`, which is the pod
    name and would split the stream (#4697)."""
    monkeypatch.setenv("OTEL_RESOURCE_ATTRIBUTES", "service.instance.id=devops-cli-job")
    tracer_module.get_tracer().increment_counter("devops_cli_command_total", 1, attributes={})

    (metric,) = otlp.metrics
    resource = {
        a["key"]: a["value"]["stringValue"]
        for a in otlp.payloads(OtlpSignal.METRICS)[0]["resourceMetrics"][0]["resource"][
            "attributes"
        ]
    }
    point = metric["sum"]["dataPoints"][0]

    assert (
        (metric["sum"]["aggregationTemporality"], metric["sum"]["isMonotonic"]),
        "process.pid" in resource or "service.version" in resource,
        "host.name" in resource,
        resource["service.instance.id"],
        int(point["startTimeUnixNano"]) < int(point["timeUnixNano"]),
    ) == ((1, True), False, False, "devops-cli-job", True)


def test_flushes_from_two_threads_send_their_deltas_in_the_order_they_collected_them(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The collector's `delta_to_cumulative` drops a delta that is not later than the last delta it
    added to the series. Two threads can flush at the same time, so a flush collects
    only when the export of the flush before it is done (#1629)."""
    from devops_cli.telemetry.exporter import OtlpSignal
    from tests.support.fakes.otlp import decode_export

    client = OTelTelemetryClient(endpoint="http://127.0.0.1:9")
    sent_payloads: list[dict[str, Any]] = []
    first_in_export, release_first = threading.Event(), threading.Event()

    def send(signal: OtlpSignal, body: bytes, content_type: str) -> None:
        if not first_in_export.is_set():
            first_in_export.set()
            release_first.wait(THREAD_HANDOFF_BOUND_SECONDS)
        sent_payloads.append(decode_export(OtlpSignal(signal), body, content_type))

    monkeypatch.setattr(client, "_queue_export", send)
    client.increment_counter("devops_cli_ai_requests_total", 1, attributes={})
    first = threading.Thread(target=client.flush)
    first.start()
    assert first_in_export.wait(THREAD_HANDOFF_BOUND_SECONDS)
    client.increment_counter("devops_cli_ai_requests_total", 2, attributes={})
    second_ready = threading.Event()

    def second_flush() -> None:
        second_ready.set()
        client.flush()

    second = threading.Thread(target=second_flush)
    second.start()
    assert second_ready.wait(THREAD_HANDOFF_BOUND_SECONDS)
    # This short window checks that the second flush sends nothing while the first export is
    # held. It opens only once the second thread is at its flush, so it times the flush's lock,
    # not a thread start-up.
    sent_during_first = wait_until(lambda: bool(sent_payloads), bound=0.2)
    release_first.set()
    first.join(THREAD_HANDOFF_BOUND_SECONDS)
    second.join(THREAD_HANDOFF_BOUND_SECONDS)

    sent = [
        float(point["asDouble"])
        for payload in sent_payloads
        for resource in payload["resourceMetrics"]
        for scope in resource["scopeMetrics"]
        for metric in scope["metrics"]
        for point in metric["sum"]["dataPoints"]
    ]
    assert (sent_during_first, sent, first.is_alive(), second.is_alive()) == (
        False,
        [1.0, 2.0],
        False,
        False,
    )


def test_a_histogram_observation_lands_in_its_bucket(otlp: FakeCollector) -> None:
    """Verify an exponential histogram buckets a 992 s review within 10% relative width (#792)."""
    emit(REVIEW_DURATION, 992.0, {"target_type": "pr"})

    (metric,) = otlp.metrics
    exp_hist = metric["exponentialHistogram"]
    point = exp_hist["dataPoints"][0]
    scale = int(point["scale"])
    offset = int(point["positive"]["offset"])
    counts = [int(c) for c in point["positive"]["bucketCounts"]]
    nonzero_idx = next(i for i, c in enumerate(counts) if c > 0)
    base = 2.0 ** (2.0**-scale)
    low = base ** (offset + nonzero_idx)
    high = base ** (offset + nonzero_idx + 1)

    assert (
        exp_hist["aggregationTemporality"],
        int(point["count"]),
        point["sum"],
        low < 992.0 <= high,
        (high - low) / 992.0 < 0.10,
    ) == (1, 1, 992.0, True, True)


def test_a_piped_command_still_emits_its_subcommand_duration(
    cli: Callable[..., Any], otlp: FakeCollector, keyring_store: FakeKeyring
) -> None:
    """Verify a command whose stderr is the runner's pipe still sends its sub-command duration
    (#5448). The terminal guard of the printed elapsed line removes no measurement."""
    result = cli("config", "show", "--format", "json")

    (metric,) = [
        metric
        for metric in otlp.metrics
        if metric["name"] == "devops_cli_subcommand_duration_seconds"
    ]
    (point,) = metric["exponentialHistogram"]["dataPoints"]
    from devops_cli.telemetry.instruments import caller_label

    assert (result.exit_code, plain_attributes(point["attributes"])) == (
        0,
        {
            "command": "config",
            "sub_command": "config show",
            "status": "ok",
            "caller": caller_label(),
        },
    )


def test_ai_calls_count_requests_tokens_and_spend_by_backend(
    otlp: FakeCollector, tmp_path: Path
) -> None:
    """Verify each call counts a request, its prompt and completion tokens, and its spend, by
    serving backend; a cached reply counts as cached and costs nothing. The gateway names
    OpenAI's API base `https://api.openai.com` as the backend of an OpenAI route (#1631)."""
    ledger = SpendLedger(db_path=tmp_path / "spend.db")
    for cached in (False, True):
        track_request_spend(
            provider="gateway",
            model="gpt-4o",
            server="example.com:4000",
            served_by="https://api.openai.com",
            prompt_tokens=1000,
            completion_tokens=200,
            cached=cached,
            ledger=ledger,
        )

    requests = otlp.points("devops_cli_ai_requests_total")
    tokens = otlp.points("devops_cli_ai_tokens_total")
    spend = otlp.points("devops_cli_ai_spend_usd_total")

    assert (
        [(a["backend"], a["cached"], v) for a, v in requests],
        sorted((a["type"], a["local"], v) for a, v in tokens),
        (len(spend), spend[0][1] > 0, spend[0][0]["backend"]),
    ) == (
        [("api", "false", 1.0), ("api", "true", 1.0)],
        [("completion", "false", 400.0), ("prompt", "false", 2000.0)],
        (1, True, "api"),
    )


@pytest.mark.parametrize(
    ("server", "served_by", "spent", "saved"),
    [
        ("example.com:4000", "http://ollama-16gib.ollama.svc.cluster.local:11434", False, True),
        ("localhost:4000", "https://api.openai.com", True, False),
        ("localhost:4000", "http://10.0.0.1:8000", True, False),
        ("localhost:4000", "http://cloud.internal:8000", True, False),
        ("localhost:4000", None, True, False),
        ("example.com:4000", None, True, False),
    ],
    ids=[
        "local-backend",
        "hosted-backend",
        "vpc-private-ip-backend",
        "internal-dns-backend",
        "local-host-unrouted",
        "hosted-host-unrouted",
    ],
)
def test_a_gateway_call_is_spend_or_savings_by_the_backend_that_served_it(
    otlp: FakeCollector,
    spend_ledger: SpendLedger,
    server: str,
    served_by: str | None,
    spent: bool,
    saved: bool,
) -> None:
    """Verify the backend a gateway reply names decides whether a call is spend or local
    savings. All traffic routed to a *.local api_base counts as local savings. All requests
    not routed to a *.local api_base count as spend (#1631). Each call adds one spend point,
    0 when the call ran locally (#1631), and its tokens say whether a local model ran them (#1672)."""
    track_request_spend(
        provider="gateway",
        model="gpt-4o",
        server=server,
        served_by=served_by,
        prompt_tokens=1000,
        completion_tokens=200,
    )

    assert (
        [v > 0 for _, v in otlp.points("devops_cli_ai_spend_usd_total")],
        {a["local"] for a, _ in otlp.points("devops_cli_ai_tokens_total")},
    ) == ([spent], {str(saved).lower()})


def test_a_local_gateway_call_with_no_backend_named_is_local_savings(
    otlp: FakeCollector, spend_ledger: SpendLedger
) -> None:
    """Verify an unrouted gateway call for a local model counts as local savings (#1631)."""
    track_request_spend(
        provider="gateway",
        model="local/devops-chat",
        server="localhost:4000",
        served_by=None,
        prompt_tokens=1000,
        completion_tokens=200,
    )

    assert (
        [v > 0 for _, v in otlp.points("devops_cli_ai_spend_usd_total")],
        {a["local"] for a, _ in otlp.points("devops_cli_ai_tokens_total")},
    ) == ([False], {"true"})


def test_a_call_priced_at_its_deployment_model_keeps_the_route_name_as_its_model_label(
    otlp: FakeCollector, spend_ledger: SpendLedger
) -> None:
    """Verify a hosted gateway call is priced at the deployment model that the gateway names,
    and its points keep the model that the client asked for, so the dashboards still group by
    the route name (#2031)."""
    track_request_spend(
        provider="gateway",
        model="devops-chat",
        server="example.com:4000",
        served_by="https://api.openai.com",
        served_model="openai/gpt-4o",
        prompt_tokens=1_000_000,
        completion_tokens=0,
    )

    assert (
        [(a["model"], v) for a, v in otlp.points("devops_cli_ai_spend_usd_total")],
        {a["model"] for a, _ in otlp.points("devops_cli_ai_tokens_total")},
        [a["model"] for a, _ in otlp.points("devops_cli_ai_requests_total")],
    ) == ([("devops-chat", 2.5)], {"devops-chat"}, ["devops-chat"])


def test_a_price_override_leaves_a_local_call_in_local_savings(
    otlp: FakeCollector, spend_ledger: SpendLedger
) -> None:
    """Verify a custom price for a local model or server books no spend: the call adds a spend
    point of 0, and its tokens count as local, so the dashboard prices them as savings (#1631)."""
    registry = get_pricing_registry()
    registry.set_custom_pricing("qwen3:8b", prompt_rate=1.0, completion_rate=2.0)
    registry.set_custom_pricing("localhost:11434", prompt_rate=1.0, completion_rate=2.0)

    track_request_spend(
        provider="ollama",
        model="qwen3:8b",
        server="localhost:11434",
        prompt_tokens=1000,
        completion_tokens=200,
    )

    assert (
        [v for _, v in otlp.points("devops_cli_ai_spend_usd_total")],
        sorted((a["type"], a["local"]) for a, _ in otlp.points("devops_cli_ai_tokens_total")),
    ) == ([0.0], [("completion", "true"), ("prompt", "true")])


def test_a_response_cache_hit_counts_one_cached_request_with_no_tokens_or_spend(
    otlp: FakeCollector, spend_ledger: SpendLedger, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify a second identical chat, which the cache answers, counts as one cached request
    that adds no tokens and no spend, and writes a cached ledger row costing nothing (#816)."""
    sent: list[str] = []

    def hosted_reply(
        _self: LLMClient, system: str, _messages: list[ChatMessage], **_: Any
    ) -> LLMResponse:
        sent.append(system)
        return LLMResponse("ok", prompt_tokens=1000, completion_tokens=200, total_tokens=1200)

    monkeypatch.setattr(LLMClient, "_openai_compat_messages", hosted_reply)
    config = AIConfig(provider="openai", model="gpt-4o", api_base_url="https://example.com/v1")
    client = LLMClient(config, api_key="sk-test")

    replies = [client.chat("system", "user", use_cache=True).cached for _ in range(2)]

    hit_tokens = [v for a, v in otlp.points("devops_cli_ai_tokens_total") if a["server"] == "cache"]
    with contextlib.closing(sqlite3.connect(spend_ledger.db_path)) as conn:
        rows = conn.execute(
            "SELECT server, cached, prompt_tokens, completion_tokens, cost_usd"
            " FROM ai_spend_records ORDER BY id"
        ).fetchall()
    assert (
        (replies, len(sent)),
        [(a["server"], a["cached"], v) for a, v in otlp.points("devops_cli_ai_requests_total")],
        sum(hit_tokens),
        [a["server"] for a, _ in otlp.points("devops_cli_ai_spend_usd_total")],
        rows[1],
    ) == (
        ([False, True], 1),
        [("example.com", "false", 1.0), ("cache", "true", 1.0)],
        0,
        ["example.com"],
        ("cache", 1, 0, 0, 0.0),
    )


def test_response_cache_lookups_and_writes_send_no_metric_of_their_own(
    otlp: FakeCollector,
) -> None:
    """Verify a cache write, hit and miss send nothing: the requests counter's `cached` label
    carries the hits, and a gauge of 1 from a short-lived process counted nothing (#816)."""
    valid_key = "llm_" + "a" * 64
    missing_key = "llm_" + "b" * 64
    cache = get_llm_response_cache()
    cache.set(valid_key, "openai", "gpt-4o", "system", "user", "reply")
    lookups = (cache.get(valid_key) is not None, cache.get(missing_key) is None)

    assert (lookups, otlp.metrics) == ((True, True), [])


def test_a_local_call_sends_its_tokens_as_local_and_no_price_of_its_own(
    otlp: FakeCollector, tmp_path: Path
) -> None:
    """Verify a local AI call sends its tokens with `local="true"` and one spend point of 0, so the
    spend series exists before the first hosted call (#1631). It sends no savings in USD: the
    dashboard prices local tokens at the reference prices of the cluster (#1672)."""
    ledger = SpendLedger(db_path=tmp_path / "spend.db")
    track_request_spend(
        provider="ollama",
        model="qwen2.5-coder:7b",
        server="http://localhost:11434",
        served_by="http://ollama-0.ollama.ollama.svc.cluster.local:11434",
        prompt_tokens=1000,
        completion_tokens=200,
        cached=False,
        ledger=ledger,
    )

    tokens = otlp.points("devops_cli_ai_tokens_total")
    spend = otlp.points("devops_cli_ai_spend_usd_total")

    assert (
        sorted((a["backend"], a["provider"], a["type"], a["local"], v) for a, v in tokens),
        [(a["backend"], a["provider"], v) for a, v in spend],
        sorted({metric["name"] for metric in otlp.metrics}),
    ) == (
        [
            ("ollama-0", "ollama", "completion", "true", 200.0),
            ("ollama-0", "ollama", "prompt", "true", 1000.0),
        ],
        [("ollama-0", "ollama", 0.0)],
        [
            "devops_cli_ai_requests_total",
            "devops_cli_ai_spend_usd_total",
            "devops_cli_ai_tokens_total",
        ],
    )


def test_ai_calls_count_requests_and_tokens_by_operation(
    otlp: FakeCollector, spend_ledger: SpendLedger
) -> None:
    """Verify a chat call counts as the `chat` operation and an embedding request as the
    `embeddings` operation, with its input tokens as prompt tokens (#1623)."""
    for model, request_type, completion in (
        ("qwen3:8b", "chat_dispatch", 200),
        ("bge-m3:latest", "embedding", 0),
    ):
        track_request_spend(
            provider="gateway",
            model=model,
            server="example.com:4000",
            prompt_tokens=1000,
            completion_tokens=completion,
            request_type=request_type,
        )

    assert (
        [(a["model"], a["operation"], v) for a, v in otlp.points("devops_cli_ai_requests_total")],
        sorted(
            (a["operation"], a["type"], v) for a, v in otlp.points("devops_cli_ai_tokens_total")
        ),
    ) == (
        [("qwen3:8b", "chat", 1.0), ("bge-m3:latest", "embeddings", 1.0)],
        [
            ("chat", "completion", 200.0),
            ("chat", "prompt", 1000.0),
            ("embeddings", "completion", 0.0),
            ("embeddings", "prompt", 1000.0),
        ],
    )


def _local_call_points(otlp: FakeCollector) -> list[tuple[str, list[tuple[str, Any]], float]]:
    """The points that one local chat call and one local embedding request send."""
    for model, request_type in (("qwen3:8b", "chat"), ("bge-m3:latest", "embedding")):
        track_request_spend(
            provider="ollama",
            model=model,
            server="localhost:11434",
            prompt_tokens=1_000_000,
            completion_tokens=0 if request_type == "embedding" else 1_000,
            request_type=request_type,
        )
    points = [
        (name, sorted(attributes.items()), value)
        for name in sorted({metric["name"] for metric in otlp.metrics})
        for attributes, value in otlp.points(name)
    ]
    otlp.clear()
    return points


def test_two_processes_with_different_references_send_the_same_local_series(
    otlp: FakeCollector, spend_ledger: SpendLedger, config: Callable[..., Path]
) -> None:
    """Verify the points of a local call do not depend on `ai.reference_model` or
    `ai.reference_embedding_model`. The workstation priced its savings at gpt-4o and the Service
    at gpt-4o-mini, and the dashboard added the two; now each process sends the same tokens and
    no price, and the prices of the dashboard price them (#1672, #2194)."""
    config(ai={"reference_model": "gpt-4o", "reference_embedding_model": "text-embedding-3-large"})
    workstation = _local_call_points(otlp)
    config(
        ai={"reference_model": "gpt-4o-mini", "reference_embedding_model": "text-embedding-3-small"}
    )
    service = _local_call_points(otlp)

    assert (len(workstation) > 0, workstation) == (True, service)


def test_a_review_sends_its_duration_and_findings_by_severity_and_status(
    otlp: FakeCollector,
) -> None:
    """Verify findings are counted once per severity and status, and a result that is not a
    ReviewResult adds none."""
    findings = [
        Finding(severity="high", title="a", location="x:1", status="VERIFIED"),
        Finding(severity="HIGH", title="b", location="x:2", status="VERIFIED"),
        Finding(severity="LOW", title="c", location="x:3", status="INVALIDATED"),
    ]
    results: list[ReviewResult | str] = [ReviewResult(findings=findings), "a raw reply"]

    record_review_metrics(results, 312.5, "path")

    assert (
        otlp.points("devops_cli_review_duration_seconds"),
        sorted(
            (a["severity"], a["status"], v) for a, v in otlp.points("devops_cli_findings_total")
        ),
    ) == (
        [({"target_type": "path"}, 312.5)],
        [("HIGH", "VERIFIED", 2.0), ("LOW", "INVALIDATED", 1.0)],
    )


@pytest.mark.parametrize(
    ("served_by", "name"),
    [
        ("http://ollama-16gib.ollama.svc.cluster.local:11434", "ollama-16gib"),
        ("ollama-0.ollama:11434", "ollama-0"),
        (None, ""),
    ],
)
def test_backends_are_named_by_their_hosts_first_label(served_by: str | None, name: str) -> None:
    """Verify a backend URL, or a bare host and port, is shortened to its host's first label."""
    assert backend_name(served_by) == name


@pytest.mark.parametrize(
    ("served_by", "served_model", "expected"),
    [
        (
            "http://ollama-48gib-fast.ollama.svc.cluster.local:11434",
            "ollama_chat/qwen3.8:27b",
            "ollama-48gib-fast",
        ),
        (None, "openrouter/deepseek/deepseek-v4.1-flash-1214:floor", "openrouter"),
        (None, "anthropic/claude-sonnet-5-5", "anthropic"),
        (None, "gemini/gemini-2.5-pro", "gemini"),
        (None, "qwen3.8:27b", ""),
        (None, None, ""),
    ],
)
def test_backend_label_uses_host_then_hosted_provider_prefix(
    served_by: str | None, served_model: str | None, expected: str
) -> None:
    """Hosted gateway calls without api_base fall back to the provider prefix of served_model (#5546)."""
    from devops_cli.telemetry.instruments import backend_label

    assert backend_label(served_by, served_model) == expected


def test_gauges_are_recorded_as_instantaneous_values(otlp: FakeCollector) -> None:
    """Verify gauge metrics emit instantaneous point-in-time values rather than accumulating deltas."""
    emit(PROJECT_ITEMS, 120.0, attributes={"milestone": "2026-11", "state": "closed"})
    tracer_module.get_tracer().flush()
    emit(PROJECT_ITEMS, 115.0, attributes={"milestone": "2026-11", "state": "closed"})
    emit(PROJECT_ITEMS, 125.0, attributes={"milestone": "2026-11", "state": "closed"})

    points = otlp.points("devops_cli_project_items")
    metric_entry = otlp.metrics[0]

    assert (
        "gauge" in metric_entry,
        PROJECT_ITEMS.kind is InstrumentKind.GAUGE,
        UPSTREAM_SERVICE_STATUS.kind is InstrumentKind.GAUGE,
        [(p[0]["milestone"], p[0]["state"], p[1]) for p in points],
    ) == (
        True,
        True,
        True,
        [("2026-11", "closed", 120.0), ("2026-11", "closed", 125.0)],
    )


def test_two_job_runs_add_up_in_the_increase_query_the_dashboards_use() -> None:
    """Two cluster Job runs that each export once add up in PromQL increase() when start times are ingested (#2039)."""

    def evaluate_promql_increase(series_points: dict[str, list[tuple[float, float]]]) -> float:
        total = 0.0
        for points in series_points.values():
            if len(points) < 2:
                continue
            total += points[-1][1] - points[0][1]
        return total

    job_1_start, job_1_end, job_1_requests = 100.0, 120.0, 2.0
    job_2_start, job_2_end, job_2_requests = 130.0, 150.0, 3.0

    series_without_created = {
        "job-1": [(job_1_end, job_1_requests)],
        "job-2": [(job_2_end, job_2_requests)],
    }
    assert evaluate_promql_increase(series_without_created) == 0.0

    series_with_created = {
        "job-1": [(job_1_start, 0.0), (job_1_end, job_1_requests)],
        "job-2": [(job_2_start, 0.0), (job_2_end, job_2_requests)],
    }
    assert evaluate_promql_increase(series_with_created) == job_1_requests + job_2_requests


_RATE_LIMIT_GAUGE_UNITS: Final[dict[str, str]] = {
    "devops_cli_github_rate_limit_limit": "1",
    "devops_cli_github_rate_limit_remaining": "1",
    "devops_cli_github_rate_limit_used": "1",
    "devops_cli_github_rate_limit_reset_seconds": "s",
}


def test_github_rate_limit_gauges_are_declared_and_documented() -> None:
    """The four GitHub rate-limit gauges (#4752) are declared in INSTRUMENTS and listed in docs."""
    declared = {instrument.name: instrument for instrument in INSTRUMENTS}
    for name, expected_unit in _RATE_LIMIT_GAUGE_UNITS.items():
        assert name in declared, f"Missing rate-limit gauge: {name}"
        inst = declared[name]
        assert inst.kind is InstrumentKind.GAUGE
        assert inst.unit == expected_unit
        assert "resource" in inst.description

    document = (REPO_ROOT / "docs" / "TELEMETRY.md").read_text(encoding="utf-8")
    for name, expected_unit in _RATE_LIMIT_GAUGE_UNITS.items():
        row = f"| `{name}` | Gauge | `{expected_unit}` |"
        assert row in document
    assert 'devops_cli_github_rate_limit_used{resource="graphql"}' in document


def test_the_parked_items_gauge_is_declared_and_documented() -> None:
    """The parked items gauge is a gauge of unit 1, its description names its labels and the parked
    item, and docs/TELEMETRY.md lists it (#9202)."""
    from devops_cli.telemetry.instruments import ROADMAP_PARKED_ITEMS

    declared = {instrument.name: instrument for instrument in INSTRUMENTS}

    assert declared["devops_cli_roadmap_parked_items"] is ROADMAP_PARKED_ITEMS
    assert (ROADMAP_PARKED_ITEMS.kind, ROADMAP_PARKED_ITEMS.unit) == (InstrumentKind.GAUGE, "1")
    assert all(label in ROADMAP_PARKED_ITEMS.description for label in ("repo", "phase", "parked"))
    assert "stage row" in ROADMAP_PARKED_ITEMS.description
    assert "implement row" in ROADMAP_PARKED_ITEMS.description
    assert "effort" in ROADMAP_PARKED_ITEMS.description  # #10047

    document = (REPO_ROOT / "docs" / "TELEMETRY.md").read_text(encoding="utf-8")
    assert f"| `{ROADMAP_PARKED_ITEMS.name}` | Gauge | `1` |" in document


def test_the_stalled_items_description_names_the_parked_item() -> None:
    """The stalled items description says that a parked item is not stalled, and
    docs/TELEMETRY.md holds the same text (#9202)."""
    from devops_cli.telemetry.instruments import ROADMAP_STALLED_ITEMS

    declared = {instrument.name: instrument for instrument in INSTRUMENTS}

    assert declared["devops_cli_roadmap_stalled_items"] is ROADMAP_STALLED_ITEMS
    assert "parked" in ROADMAP_STALLED_ITEMS.description
    assert "effort" in ROADMAP_STALLED_ITEMS.description  # #10047
    assert "open dependency" in ROADMAP_STALLED_ITEMS.description  # #10259
    assert "recorded date" in ROADMAP_STALLED_ITEMS.description  # #11685

    document = (REPO_ROOT / "docs" / "TELEMETRY.md").read_text(encoding="utf-8")
    row = (
        f"| `{ROADMAP_STALLED_ITEMS.name}` | Gauge | `{ROADMAP_STALLED_ITEMS.unit}` | "
        f"{ROADMAP_STALLED_ITEMS.description}. |"
    )
    assert row in document


def test_the_conflict_gauge_description_names_the_active_peer_rule() -> None:
    """The description of the conflict gauge says that an active entry counts only when
    `conflict_with` names at least one active entry, and docs/TELEMETRY.md holds the same text
    (#11957)."""
    from devops_cli.telemetry.instruments import BRAIN_CONFLICTS_OPEN

    description = BRAIN_CONFLICTS_OPEN.description

    assert "at least one active entry" in description
    assert "conflict_with" in description

    document = (REPO_ROOT / "docs" / "TELEMETRY.md").read_text(encoding="utf-8")
    row = (
        f"| `{BRAIN_CONFLICTS_OPEN.name}` | Gauge | `{BRAIN_CONFLICTS_OPEN.unit}` | "
        f"{description}. |"
    )
    assert row in document


def test_prime_counter_emits_zero_before_first_increment(otlp: FakeCollector) -> None:
    """`prime_counter` exports a zero sample with matching attributes before the first increment (#5210)."""
    from devops_cli.telemetry.instruments import COMMAND_TOTAL, prime_counter

    first = {"command": "lint", "outcome": "pass"}
    second = {"command": "format", "outcome": "pass"}

    prime_counter(COMMAND_TOTAL, [first, second])
    emit(COMMAND_TOTAL, 1.0, first)
    emit(COMMAND_TOTAL, 1.0, second)

    points = otlp.points(COMMAND_TOTAL.name)
    for labels in (first, second):
        matching = [(idx, attrs, val) for idx, (attrs, val) in enumerate(points) if attrs == labels]
        assert len(matching) == 2
        assert matching[0][2] == 0.0
        assert matching[1][2] == 1.0
        assert matching[0][1] == matching[1][1]
        assert matching[0][0] < matching[1][0]


def test_prime_counter_with_no_label_sets_emits_nothing(otlp: FakeCollector) -> None:
    """`prime_counter` with no known label sets emits no zero sample (#5210)."""
    from devops_cli.telemetry.instruments import COMMAND_TOTAL, prime_counter

    prime_counter(COMMAND_TOTAL, [])

    assert otlp.points(COMMAND_TOTAL.name) == []


def test_prime_counter_rejects_non_counter_instrument() -> None:
    """`prime_counter` rejects gauges and histograms with `ValueError` (#5210)."""
    from devops_cli.telemetry.instruments import prime_counter

    with pytest.raises(ValueError, match="counter"):
        prime_counter(REVIEW_DURATION, [{"target": "branch"}])


def test_count_command_in_a_cluster_pod_writes_a_zero_sample_first(
    otlp: FakeCollector, monkeypatch: pytest.MonkeyPatch
) -> None:
    """In a cluster pod, `_count_command` writes a zero sample before the first count (#6425)."""
    from devops_cli.main import _count_command
    from devops_cli.telemetry.instruments import COMMAND_TOTAL
    from devops_cli.telemetry.sigterm_export import command_labels

    monkeypatch.setenv("KUBERNETES_SERVICE_HOST", "192.0.2.1")
    _count_command("roadmap", "ok", "ok")

    expected = command_labels("roadmap", "ok", "ok")
    points = otlp.points(COMMAND_TOTAL.name)
    assert points == [(expected, 0.0), (expected, 1.0)]


def test_count_command_writes_a_zero_sample_for_each_used_label_set(
    otlp: FakeCollector, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Each used label set gets a zero sample before its increment in a cluster pod (#6425)."""
    from devops_cli.main import _count_command
    from devops_cli.telemetry.instruments import COMMAND_TOTAL
    from devops_cli.telemetry.sigterm_export import command_labels

    monkeypatch.setenv("KUBERNETES_SERVICE_HOST", "192.0.2.1")
    _count_command("roadmap", "ok", "ok")
    _count_command("roadmap", "error", "handled_error")

    ok_labels = command_labels("roadmap", "ok", "ok")
    err_labels = command_labels("roadmap", "error", "handled_error")
    points = otlp.points(COMMAND_TOTAL.name)
    assert points == [
        (ok_labels, 0.0),
        (ok_labels, 1.0),
        (err_labels, 0.0),
        (err_labels, 1.0),
    ]


def test_count_command_outside_a_cluster_pod_writes_no_zero_sample(
    otlp: FakeCollector, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Outside a cluster pod, `_count_command` writes only the single increment (#6425)."""
    from devops_cli.main import _count_command
    from devops_cli.telemetry.instruments import COMMAND_TOTAL
    from devops_cli.telemetry.sigterm_export import command_labels

    monkeypatch.delenv("KUBERNETES_SERVICE_HOST", raising=False)
    _count_command("roadmap", "ok", "ok")

    expected = command_labels("roadmap", "ok", "ok")
    points = otlp.points(COMMAND_TOTAL.name)
    assert points == [(expected, 1.0)]


def test_the_last_success_gauge_description_names_the_process_start() -> None:
    """Test first for #9153: the description of the last success gauge says that the gauge holds
    the process start time until the first successful run of the task."""
    description = BRAIN_TASK_LAST_SUCCESS_TIMESTAMP_SECONDS.description

    assert ("process start time" in description, "first successful run" in description) == (
        True,
        True,
    )


@pytest.mark.parametrize(
    "instrument",
    [
        instruments_module.GITHUB_REQUESTS_TOTAL,
        instruments_module.SERVICE_JOB_SUSPENDED,
        instruments_module.ROADMAP_ROW_SECONDS,
    ],
    ids=["counter", "gauge", "histogram"],
)
@pytest.mark.parametrize("label", ["repo", "repository"])
def test_the_repository_label_of_each_metric_is_the_casefolded_key(
    otlp: FakeCollector, instrument: instruments_module.Instrument, label: str
) -> None:
    """A GitHub name ignores case, so two spellings of one repository are one series. Each other
    label, and a `repo` that names no repository, keep their value (ADR 0022, #11826)."""
    for repo in ("Example-Org/App", "example-org/app", "other"):
        instruments_module.emit(instrument, 1.0, attributes={label: repo, "row": "Refine"})

    assert {tuple(sorted(labels.items())) for labels, _ in otlp.points(instrument.name)} == {
        ((label, "example-org/app"), ("row", "Refine")),
        ((label, "other"), ("row", "Refine")),
    }
