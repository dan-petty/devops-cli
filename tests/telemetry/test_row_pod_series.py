"""The series of the roadmap row pods (#11126).

A row pod runs the rows of one sweep, or the metrics of each repository, and ends. No Prometheus
scrapes it, so a series that it writes to `GLOBAL_METRICS` is lost. The guards of this module read
the source of `roadmap/` and `github/`: each series there is a declared instrument, or a series
that the Service process also writes. The other tests hold the zero sample before a count, the
labels of the gauges, the number of series of one sweep pod, and the `anchored` range of each
query of a count. The test of a writer that needs a cluster or GitHub is in the test file of that
writer: `stage`, `watch`, `implement` and the failed deliveries.
"""

from __future__ import annotations

import ast
import json
import re
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import NamedTuple

import pytest
import yaml

from devops_cli.config import constants
from devops_cli.roadmap.failure import FailureClass, retry_after
from devops_cli.roadmap.implement.consecutive_failures import ConsecutiveFailures
from devops_cli.roadmap.project_review import sre_signals
from devops_cli.roadmap.run import FailureLedger, JobRow, run_due_jobs
from devops_cli.roadmap.sweep import SWEEP_ROWS
from devops_cli.telemetry.instruments import (
    SERVICE_FIX_CHECKS_JOBS_TOTAL,
    SERVICE_IMPLEMENT_CONSECUTIVE_FAILURES,
    SERVICE_IMPLEMENT_FAILURES_TOTAL,
    SERVICE_IMPLEMENT_HOLD_START_TIMESTAMP,
    SERVICE_IMPLEMENT_JOBS_TOTAL,
    SERVICE_IMPLEMENT_REPAIR_ROUNDS_TOTAL,
    SERVICE_IMPLEMENT_TOKENS_TOTAL,
    SERVICE_JOB_RETRY_AFTER_SECONDS,
    SERVICE_JOB_SUSPENDED,
    SERVICE_JOBS_TOTAL,
    SERVICE_SERIES_NAMES,
    SERVICE_STAGE_JOBS_TOTAL,
    SERVICE_WEBHOOK_DELIVERY_FAILURES,
    emit_primed,
)
from devops_cli.telemetry.metrics import GLOBAL_METRICS
from tests.support.fakes.otlp import FakeCollector
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.paths import REPO_ROOT
from tests.support.roadmap_run import NOW, REPO, lane_table

SOURCE = REPO_ROOT / "src" / "devops_cli"
DASHBOARDS = REPO_ROOT / "k8s" / "devops" / "dashboards"
CATALOG = SOURCE / "roadmap" / "project_review" / "catalog.yaml"

ROW_POD_COUNTERS = (
    SERVICE_JOBS_TOTAL,
    SERVICE_STAGE_JOBS_TOTAL,
    SERVICE_FIX_CHECKS_JOBS_TOTAL,
    SERVICE_IMPLEMENT_JOBS_TOTAL,
    SERVICE_IMPLEMENT_FAILURES_TOTAL,
    SERVICE_IMPLEMENT_REPAIR_ROUNDS_TOTAL,
    SERVICE_IMPLEMENT_TOKENS_TOTAL,
)
ROW_POD_GAUGES = (
    SERVICE_JOB_SUSPENDED,
    SERVICE_JOB_RETRY_AFTER_SECONDS,
    SERVICE_IMPLEMENT_CONSECUTIVE_FAILURES,
    SERVICE_IMPLEMENT_HOLD_START_TIMESTAMP,
    SERVICE_WEBHOOK_DELIVERY_FAILURES,
)
# The OTLP series of one short pod that `docs/TELEMETRY.md` allows.
MAX_SERIES_OF_A_SHORT_POD = 150


class Write(NamedTuple):
    """One write to `GLOBAL_METRICS`: the line, and the name of the series. A name that is no
    constant of `config/constants.py` is the text of the argument."""

    line: int
    series: str


def _writes(source: str) -> Iterator[Write]:
    """Each call of a method of `GLOBAL_METRICS` with an argument in the text of a module."""
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            continue
        owner = node.func.value
        if not isinstance(owner, ast.Name) or owner.id != "GLOBAL_METRICS":
            continue
        names = [*node.args[:1], *(word.value for word in node.keywords if word.arg == "name")]
        for name in names:
            text = ast.unparse(name)
            yield Write(node.lineno, str(getattr(constants, text, text)))


def _undeclared(path: str, source: str) -> list[str]:
    """One message for each write of `source` that names no series of the Service process."""
    return [
        f"{path}:{write.line} writes {write.series} to GLOBAL_METRICS, which no Prometheus "
        "scrapes in a row pod: declare an Instrument and send it with emit"
        for write in _writes(source)
        if write.series not in SERVICE_SERIES_NAMES
    ]


def _modules(*folders: str) -> dict[str, str]:
    """The text of each module below the folders of the package, by its path in the package."""
    return {
        str(path.relative_to(SOURCE)): path.read_text(encoding="utf-8")
        for folder in folders
        for path in sorted((SOURCE / folder).rglob("*.py"))
    }


# ── The guards ────────────────────────────────────────────────────────────────


def test_a_row_pod_module_writes_only_a_series_of_the_service_to_the_registry() -> None:
    """A module of `roadmap/` or `github/` writes to `GLOBAL_METRICS` only the 4 series that the
    Service process writes too. The found writes prove that the guard reads the modules."""
    modules = _modules("roadmap", "github")

    assert [message for path, text in modules.items() for message in _undeclared(path, text)] == []
    assert {write.series for text in modules.values() for write in _writes(text)} == {
        "devops_cli_service_budget_holds_total",
        "devops_cli_service_budget_limit_requests",
        "devops_cli_service_budget_spent_requests",
        "devops_cli_service_job_create_refused",
    }


def test_the_code_of_the_service_process_writes_each_series_of_the_service() -> None:
    """`SERVICE_SERIES_NAMES` holds 8 names, none of a row pod, and the code of the Service
    process has a write of each one."""
    modules = _modules("server") | {
        path: text
        for path, text in _modules("roadmap").items()
        if path in {"roadmap/shared_state.py", "roadmap/job_launcher.py"}
    }
    written = {write.series for text in modules.values() for write in _writes(text)}

    assert len(SERVICE_SERIES_NAMES) == 8
    assert SERVICE_SERIES_NAMES - written == set()
    assert (
        SERVICE_SERIES_NAMES & {series.name for series in (*ROW_POD_COUNTERS, *ROW_POD_GAUGES)}
        == set()
    )


def test_the_guard_names_the_file_the_line_and_the_series_of_an_undeclared_write() -> None:
    """A module that writes a gauge which the Service does not declare fails the guard."""
    source = 'from x import GLOBAL_METRICS\n\nGLOBAL_METRICS.set_gauge("example_waiting", 1.0)\n'

    (message,) = _undeclared("roadmap/example.py", source)

    assert message.startswith("roadmap/example.py:3 writes 'example_waiting' to GLOBAL_METRICS")


# ── The zero sample ───────────────────────────────────────────────────────────


def _due_table(rows: tuple[JobRow, ...]) -> tuple[JobRow, ...]:
    """The rows with a runner that does nothing, each due in each round."""
    return tuple(
        replace(
            row,
            interval=None,
            cadence=None,
            batch_keys=(),
            first_run_due=True,
            due_rule=None,
        )
        for row in lane_table(rows)
    )


def _stage_row_points(
    store: InMemoryRoadmapStore, tmp_path: Path, otlp: FakeCollector
) -> list[tuple[dict[str, str], float]]:
    """The points of the job counter after one round of only the row `stage`."""
    table = _due_table(tuple(row for row in SWEEP_ROWS if row.name == "stage"))
    assert run_due_jobs(REPO, store, table=table, data_dir=tmp_path, now=NOW) == ("stage",)
    return otlp.points(SERVICE_JOBS_TOTAL.name)


LABELS = {"repo": REPO, "row": "stage", "result": "success", "severity": "ok", "class": "none"}


def test_a_row_sends_a_zero_sample_of_its_label_set(
    seeded_store: InMemoryRoadmapStore,
    tmp_path: Path,
    otlp: FakeCollector,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """In a cluster pod, the point of 0 comes before the count, in the same series, and no other
    label set gets a point. The registry of the process holds no series of the counter."""
    monkeypatch.setenv(constants.CONST_K8S_SERVICE_HOST_ENV, "192.0.2.10")

    points = _stage_row_points(seeded_store, tmp_path, otlp)

    assert points == [(LABELS, 0.0), (LABELS, 1.0)]
    assert SERVICE_JOBS_TOTAL.name not in GLOBAL_METRICS.export_prometheus_text()


def test_a_workstation_sends_no_zero_sample(
    seeded_store: InMemoryRoadmapStore,
    tmp_path: Path,
    otlp: FakeCollector,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv(constants.CONST_K8S_SERVICE_HOST_ENV, raising=False)

    assert _stage_row_points(seeded_store, tmp_path, otlp) == [(LABELS, 1.0)]


def test_a_count_with_no_label_gets_its_zero_sample(
    otlp: FakeCollector, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(constants.CONST_K8S_SERVICE_HOST_ENV, "192.0.2.10")

    emit_primed(SERVICE_JOBS_TOTAL, 1.0, {})

    assert otlp.points(SERVICE_JOBS_TOTAL.name) == [({}, 0.0), ({}, 1.0)]


# ── The gauges ────────────────────────────────────────────────────────────────


def test_the_ledger_sends_the_suspension_and_the_wait_of_a_row(
    tmp_path: Path, otlp: FakeCollector
) -> None:
    """The round that reaches the limit sends 1 and the seconds before the next probe round."""
    ledger = FailureLedger(limit=1, record=tmp_path / "failures.json")

    ledger.failed(REPO, "implement", "input", FailureClass.PROVIDER.value, NOW)

    labels = {"repo": REPO, "row": "implement", "class": "provider"}
    wait = retry_after(FailureClass.PROVIDER.value).total_seconds()
    assert wait > 0
    assert otlp.points(SERVICE_JOB_SUSPENDED.name) == [(labels, 1.0)]
    assert otlp.points(SERVICE_JOB_RETRY_AFTER_SECONDS.name) == [(labels, wait)]
    served = GLOBAL_METRICS.export_prometheus_text()
    assert SERVICE_JOB_SUSPENDED.name not in served
    assert SERVICE_JOB_RETRY_AFTER_SECONDS.name not in served


def test_the_third_stop_in_a_row_sends_three_consecutive_failures(
    tmp_path: Path, otlp: FakeCollector
) -> None:
    tracker = ConsecutiveFailures(record=tmp_path / "consecutive.json")

    for _ in range(3):
        tracker.failed(REPO, FailureClass.PLAN_DEFECT.value)

    labels = {"repo": REPO, "class": "plan_defect"}
    assert otlp.points(SERVICE_IMPLEMENT_CONSECUTIVE_FAILURES.name) == [(labels, 3.0)]
    assert (
        SERVICE_IMPLEMENT_CONSECUTIVE_FAILURES.name not in GLOBAL_METRICS.export_prometheus_text()
    )


# ── The series budget of a sweep pod ──────────────────────────────────────────


def test_a_sweep_of_nine_repositories_stays_inside_the_series_budget(
    seeded_store: InMemoryRoadmapStore,
    tmp_path: Path,
    otlp: FakeCollector,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A success of each row of a sweep for 9 repositories, one stage Job, one fix-checks Job and
    one delivered implement Job give 144 + 5 series. The zero sample of a label set is in the
    series of its count, so it adds none."""
    monkeypatch.setenv(constants.CONST_K8S_SERVICE_HOST_ENV, "192.0.2.10")
    repos = [f"example/app-{number}" for number in range(9)]
    table = _due_table(SWEEP_ROWS)

    for repo in repos:
        ran = run_due_jobs(repo, seeded_store, table=table, data_dir=tmp_path, now=NOW)
        assert len(ran) == len(SWEEP_ROWS)
    of_class = {"repo": repos[0], "item_class": "feat"}
    emit_primed(
        SERVICE_STAGE_JOBS_TOTAL, 1.0, {"repo": repos[0], "result": "created", "class": "none"}
    )
    emit_primed(SERVICE_FIX_CHECKS_JOBS_TOTAL, 1.0, {"repo": repos[0], "result": "created"})
    emit_primed(
        SERVICE_IMPLEMENT_JOBS_TOTAL, 1.0, {**of_class, "size_bucket": "m", "result": "succeeded"}
    )
    emit_primed(SERVICE_IMPLEMENT_REPAIR_ROUNDS_TOTAL, 1.0, of_class)
    emit_primed(SERVICE_IMPLEMENT_TOKENS_TOTAL, 1200.0, of_class)

    series = {
        (instrument.name, frozenset(labels.items()))
        for instrument in (*ROW_POD_COUNTERS, *ROW_POD_GAUGES)
        for labels, _value in otlp.points(instrument.name)
    }
    assert len(series) == len(SWEEP_ROWS) * len(repos) + 5 == 149
    assert len(series) <= MAX_SERIES_OF_A_SHORT_POD


# ── The queries of a count ────────────────────────────────────────────────────


def _panel_queries() -> Iterator[tuple[str, str]]:
    """The name and the text of each query of each product dashboard."""
    for path in sorted(DASHBOARDS.glob("*.json")):
        panels = json.loads(path.read_text(encoding="utf-8"))["panels"]
        for panel in (*panels, *(inner for row in panels for inner in row.get("panels", ()))):
            for target in panel.get("targets", ()):
                name = f"{path.name} panel {panel['title']!r} refId {target.get('refId')}"
                yield name, str(target.get("expr", ""))


def _review_queries() -> Iterator[tuple[str, str]]:
    """The name and the text of the query of each fact and of each template of the signals."""
    for fact in yaml.safe_load(CATALOG.read_text(encoding="utf-8"))["facts"]:
        yield f"fact {fact['id']}", str(fact.get("query", ""))
    for name, value in vars(sre_signals).items():
        if isinstance(value, str) and "[{window}]" in value:
            yield f"template {name}", value


def _ranges(query: str) -> Iterator[tuple[str, bool]]:
    """Each range of a row pod counter in `query`: the counter, and whether it is `anchored`."""
    names = "|".join(counter.name for counter in ROW_POD_COUNTERS)
    # A matcher value such as `{repo}` holds braces, so each quoted text is read as one.
    selector = r"\{(?:\"[^\"]*\"|[^\"\[])*\}"
    for found in re.finditer(rf"({names})(?:{selector})?\[[^\]]+\]( anchored)?", query):
        yield found[1], found[2] is not None


def test_each_range_of_a_row_pod_counter_is_anchored() -> None:
    """A row pod sends 0 and N and ends, and a bare range gives up to 1.5 N for it. So each range
    of a row pod counter in a panel, a fact and a template is `anchored`. The rules and the
    recorded SLO series compare with 0 or give a ratio, so this test does not read them."""
    ranges = [
        (name, counter, anchored)
        for name, query in (*_panel_queries(), *_review_queries())
        for counter, anchored in _ranges(query)
    ]

    assert {counter for _, counter, _ in ranges} == {counter.name for counter in ROW_POD_COUNTERS}
    assert {name.partition(" ")[0] for name, _, _ in ranges} >= {"fact", "template"}
    assert sorted({name for name, _, anchored in ranges if not anchored}) == []


def test_a_bare_range_of_a_row_pod_counter_is_found_with_each_form_of_matcher() -> None:
    """The reader of the ranges finds a bare range beside an anchored one, and with a placeholder
    in a matcher as a fact and a template write it."""
    name = SERVICE_JOBS_TOTAL.name
    query = (
        f'sum(increase({name}{{repo="{{repo}}"}}[{{range}}])) / '
        f'sum(rate({name}{{{{repo="{{repo}}"}}}}[{{window}}] anchored)) + increase({name}[1h])'
    )

    assert list(_ranges(query)) == [(name, False), (name, True), (name, False)]
