"""The fact catalog of the project review and its JSON Schema (#4692): the loader refuses a fact
with no id or section, an unknown section, placeholder or fact, two facts with one id, a Service
metric query with no `{repo}`, a query by node, a rows fact by namespace or pod outside the
project namespaces (#6615), a base metric that the query does not read, a `not_before` that is not
UTC and a `no_series_reason` with a base (#6612); fills the placeholders of a window; gives the
stage SLI by the outcomes of the stage items; and counts the implement Workflows that start in the
window (#6612, #10906), and leaves the always-firing `Watchdog` alert out of the firing
series-hours (#8174)."""

from __future__ import annotations

import copy
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
import yaml

from devops_cli.exceptions.roadmap import RoadmapReviewError
from devops_cli.github.repo_ref import RepoRef
from devops_cli.roadmap.project_review.catalog import (
    COLOR_ROLES,
    Catalog,
    Shape,
    load_catalog,
    render_query,
    window_placeholders,
)
from devops_cli.roadmap.project_review.data import ReviewWindow, WindowKind
from tests.support.promtool import promtool

NAMESPACES = ("devops", "llm")
WINDOW = ReviewWindow(
    kind=WindowKind.PERIOD,
    id="w",
    base_sha="a" * 40,
    head_sha="b" * 40,
    start=datetime(2026, 11, 4, 14, 51, 23, tzinfo=UTC),
    end=datetime(2026, 11, 11, 14, 51, 23, tzinfo=UTC),
    previous_id=None,
)
VALKEY_PODS = 'max by (namespace, pod) (redis_memory_max_bytes{namespace=~"{namespaces}"} == 0)'
# A `by (...)` or `on (...)` clause that names a workload label, and a positive namespace matcher.
WORKLOAD_GROUPING = re.compile(r"\b(?:by|on)\s*\([^)]*\b(?:namespace|pod)\b")
POSITIVE_NAMESPACE = re.compile(r'\bnamespace\s*=~?\s*"')
STAGE = 'sum(increase(devops_cli_service_jobs_total{{row="stage"{repo}}}[{{range}}]))'
VALID: dict[str, Any] = {
    "version": 1,
    "sections": [{"id": "service", "title": "Service"}, {"id": "activity", "title": "Activity"}],
    "readers": {"prometheus": {"retention": "30d", "requires": ["setting:prometheus.url"]}},
    "facts": [
        {
            "id": "prometheus.example",
            "reader": "prometheus",
            "section": "service",
            "query": STAGE.format(repo=', repo="{repo}"'),
            "shape": "scalar",
            "unit": "runs",
            "definition": "The stage rounds of the repository.",
        },
        {
            "id": "github.example",
            "reader": "github",
            "section": "activity",
            "query": "repos/{repo}/releases",
            "value": "length",
            "unit": "releases",
            "definition": "The releases.",
        },
    ],
    "disagreements": [],
}


def _load(tmp_path: Path, change: Any) -> Catalog:
    """Load `VALID` after `change` edits a copy of it."""
    document = copy.deepcopy(VALID)
    change(document)
    path = tmp_path / "catalog.yaml"
    path.write_text(yaml.safe_dump(document), encoding="utf-8")
    return load_catalog(path)


def _refusal(tmp_path: Path, change: Any) -> str:
    with pytest.raises(RoadmapReviewError) as raised:
        _load(tmp_path, change)
    return str(raised.value)


def test_a_valid_catalog_loads_its_sections_readers_and_facts(tmp_path: Path) -> None:
    path = tmp_path / "catalog.yaml"
    path.write_text(yaml.safe_dump(VALID), encoding="utf-8")

    catalog = load_catalog(path)

    assert (
        [section.id for section in catalog.sections],
        [fact.id for fact in catalog.facts],
        catalog.readers["prometheus"].retention_days,
        catalog.readers["prometheus"].requires,
    ) == (
        ["service", "activity"],
        ["prometheus.example", "github.example"],
        30,
        ("setting:prometheus.url",),
    )


def test_a_fact_with_no_id_names_its_index_and_the_field(tmp_path: Path) -> None:
    text = _refusal(tmp_path, lambda doc: doc["facts"][1].pop("id"))

    assert "fact 2" in text
    assert "`id`" in text


def test_a_fact_with_no_section_names_the_fact_and_the_field(tmp_path: Path) -> None:
    text = _refusal(tmp_path, lambda doc: doc["facts"][0].pop("section"))

    assert "prometheus.example" in text
    assert "`section`" in text


def test_a_section_that_the_catalog_does_not_list_is_refused(tmp_path: Path) -> None:
    text = _refusal(tmp_path, lambda doc: doc["facts"][0].update(section="unknown"))

    assert "prometheus.example" in text
    assert "unknown" in text


def test_two_facts_with_one_id_are_refused(tmp_path: Path) -> None:
    text = _refusal(tmp_path, lambda doc: doc["facts"][1].update(id="prometheus.example"))

    assert "prometheus.example" in text
    assert "two facts" in text


def test_a_disagreement_that_names_an_unknown_fact_is_refused(tmp_path: Path) -> None:
    pair = {
        "id": "spend",
        "left": "prometheus.example",
        "right": "prometheus.unknown",
        "tolerance": 0.1,
        "definition": "Two counters of one spend.",
    }
    text = _refusal(tmp_path, lambda doc: doc["disagreements"].append(pair))

    assert "spend" in text
    assert "prometheus.unknown" in text


def test_an_unknown_placeholder_names_the_fact_and_the_query(tmp_path: Path) -> None:
    text = _refusal(tmp_path, lambda doc: doc["facts"][1].update(query="repos/{owner}/releases"))

    assert "github.example" in text
    assert "`query`" in text
    assert "{owner}" not in text


def test_a_service_metric_query_with_no_repo_names_the_fact(tmp_path: Path) -> None:
    query = 'sum(increase(devops_cli_service_jobs_total{row="stage"}[{range}]))'

    text = _refusal(
        tmp_path, lambda doc: doc["facts"][0].update(id="prometheus.stage_runs", query=query)
    )

    assert "prometheus.stage_runs" in text
    assert "{repo}" in text


@pytest.mark.parametrize(
    "query",
    [
        'sum(increase(devops_cli_service_jobs_total{row="stage", result="success"}[{range}])) / '
        'sum(increase(devops_cli_service_jobs_total{repo="{repo}", row="stage"}[{range}]))',
        'sum(devops_cli_service_jobs_total) / sum(devops_cli_service_jobs_total{repo="{repo}"})',
        'sum(devops_cli_service_jobs_total{repo="x", row="{repo}"})',
    ],
)
def test_each_service_metric_selector_of_a_query_must_name_the_repository(
    tmp_path: Path, query: str
) -> None:
    """A ratio whose numerator has no repository matcher adds the repositories together, the error
    that gave the SLO 1 of the Service 0.927 for 0.372 (#4692)."""
    text = _refusal(
        tmp_path, lambda doc: doc["facts"][0].update(id="prometheus.service_slo1", query=query)
    )

    assert ("prometheus.service_slo1" in text, "devops_cli_service_jobs_total" in text) == (
        True,
        True,
    )


def test_a_base_metric_of_the_service_must_name_the_repository(tmp_path: Path) -> None:
    text = _refusal(
        tmp_path,
        lambda doc: doc["facts"][0].update(base='devops_cli_service_jobs_total{row="stage"}'),
    )

    assert ("prometheus.example" in text, "`base`" in text) == (True, True)


def test_a_github_fact_with_a_base_metric_is_refused(tmp_path: Path) -> None:
    text = _refusal(tmp_path, lambda doc: doc["facts"][1].update(base="up"))

    assert ("github.example" in text, "`base`" in text) == (True, True)


def test_a_query_by_node_names_the_fact(tmp_path: Path) -> None:
    query = 'sum by (node) (kube_pod_container_resource_requests{resource="memory"})'

    text = _refusal(
        tmp_path,
        lambda doc: doc["facts"][0].update(id="prometheus.memory_requests", query=query),
    )

    assert "prometheus.memory_requests" in text
    assert "`query`" in text


def test_a_github_fact_with_no_value_program_is_refused(tmp_path: Path) -> None:
    text = _refusal(tmp_path, lambda doc: doc["facts"][1].pop("value"))

    assert "github.example" in text
    assert "`value`" in text


def test_the_placeholders_of_a_seven_day_window_keep_the_label_braces() -> None:
    window = ReviewWindow(
        kind=WindowKind.PERIOD,
        id="w",
        base_sha="a" * 40,
        head_sha="b" * 40,
        start=datetime(2026, 11, 4, 14, 51, 23, tzinfo=UTC),
        end=datetime(2026, 11, 11, 14, 51, 23, tzinfo=UTC),
        previous_id=None,
    )
    template = 'sum(increase(devops_cli_service_jobs_total{repo="{repo}"}[{range}]))'

    sent = render_query(template, window_placeholders(window, "example/project", NAMESPACES))

    assert sent == ('sum(increase(devops_cli_service_jobs_total{repo="example/project"}[604800s]))')
    assert render_query(
        "{start}..{end} {base} {head}", window_placeholders(window, "x/y", NAMESPACES)
    ) == (f"2026-11-04T14:51:23Z..2026-11-11T14:51:23Z {'a' * 40} {'b' * 40}")


@pytest.mark.parametrize("repo", ["Example/My.Project", "example/" + "a" * 70])
def test_the_label_placeholders_give_the_label_values_of_the_repository(repo: str) -> None:
    """The Service puts the labels `roadmap.devops-cli/owner` and `roadmap.devops-cli/repo` on its
    Jobs and pods, and kube-state-metrics exports them (#10855)."""
    template = (
        'kube_job_labels{label_roadmap_devops_cli_owner="{owner_label}", '
        'label_roadmap_devops_cli_repo="{repo_label}"}'
    )

    sent = render_query(template, window_placeholders(WINDOW, repo, NAMESPACES))

    ref = RepoRef(repo)
    assert sent == (
        f'kube_job_labels{{label_roadmap_devops_cli_owner="{ref.owner_label}", '
        f'label_roadmap_devops_cli_repo="{ref.repo_label}"}}'
    )


def test_the_label_placeholders_load(tmp_path: Path) -> None:
    query = (
        "count(max by (namespace, job_name) (kube_job_labels{"
        'label_roadmap_devops_cli_owner="{owner_label}", '
        'label_roadmap_devops_cli_repo="{repo_label}"}))'
    )

    def add(doc: dict[str, Any]) -> None:
        doc["facts"][0].update(id="prometheus.jobs", query=query, unit="jobs")

    assert _load(tmp_path, add).facts[0].query == query


def test_the_name_slug_placeholder_is_refused(tmp_path: Path) -> None:
    """The label placeholders replace `{name_slug}` (#10855)."""
    query = 'count(kube_job_status_start_time{job_name=~"devops-cli-implement-{name_slug}-.+"})'

    text = _refusal(tmp_path, lambda doc: doc["facts"][0].update(query=query))

    assert ("prometheus.example" in text, "`query`" in text) == (True, True)


def test_a_rows_fact_in_the_project_namespaces_loads(tmp_path: Path) -> None:
    def add(doc: dict[str, Any]) -> None:
        doc["facts"][0].update(id="prometheus.valkey_pods", query=VALKEY_PODS, shape="rows")

    catalog = _load(tmp_path, add)

    assert catalog.facts[0].query == VALKEY_PODS


def test_the_namespaces_placeholder_gives_the_project_namespaces_as_one_alternation() -> None:
    sent = render_query(VALKEY_PODS, window_placeholders(WINDOW, "example/project", NAMESPACES))

    assert sent == 'max by (namespace, pod) (redis_memory_max_bytes{namespace=~"devops|llm"} == 0)'


def _rows_fact(fact_id: str, query: str) -> Any:
    return lambda doc: doc["facts"][0].update(id=fact_id, query=query, shape="rows")


def test_a_rows_fact_by_namespace_with_no_matcher_names_the_fact_and_the_label(
    tmp_path: Path,
) -> None:
    query = "max by (namespace, pod) (redis_memory_max_bytes == 0)"

    text = _refusal(tmp_path, _rows_fact("prometheus.valkey_pods", query))

    assert ("prometheus.valkey_pods" in text, "`query`" in text, "`namespace`" in text) == (
        True,
        True,
        True,
    )


def test_a_rows_fact_that_joins_on_pod_with_no_matcher_names_the_label(tmp_path: Path) -> None:
    query = (
        "sum by (resource) (kube_pod_container_resource_requests * on (pod) group_left() "
        "kube_pod_status_ready)"
    )

    text = _refusal(tmp_path, _rows_fact("prometheus.requests", query))

    assert ("prometheus.requests" in text, "`pod`" in text) == (True, True)


def test_a_negative_namespace_matcher_does_not_scope_a_rows_fact(tmp_path: Path) -> None:
    query = 'max by (namespace, pod) (redis_memory_max_bytes{namespace!="kube-system"} == 0)'

    text = _refusal(tmp_path, _rows_fact("prometheus.valkey_pods", query))

    assert "prometheus.valkey_pods" in text


def test_a_scalar_fact_by_namespace_loads_because_its_answer_has_no_label(tmp_path: Path) -> None:
    query = "count(count by (namespace, pod) (kube_pod_info))"

    catalog = _load(tmp_path, lambda doc: doc["facts"][0].update(id="prometheus.pods", query=query))

    assert (catalog.facts[0].shape, catalog.facts[0].query) == (Shape.SCALAR, query)


def test_a_rows_fact_whose_base_reads_all_namespaces_names_the_base(tmp_path: Path) -> None:
    """The probe of the base reads the namespaces of the query, else a series of another project
    makes an empty answer of the project `ok` (#6615)."""

    def add(doc: dict[str, Any]) -> None:
        doc["facts"][0].update(
            id="prometheus.valkey_pods",
            query=VALKEY_PODS,
            shape="rows",
            base="redis_memory_max_bytes",
        )

    text = _refusal(tmp_path, add)

    assert ("prometheus.valkey_pods" in text, "`base`" in text, "`namespace`" in text) == (
        True,
        True,
        True,
    )


def test_a_rows_fact_whose_base_holds_the_project_namespaces_loads(tmp_path: Path) -> None:
    base = 'redis_memory_max_bytes{namespace=~"{namespaces}"}'

    def add(doc: dict[str, Any]) -> None:
        doc["facts"][0].update(
            id="prometheus.valkey_pods", query=VALKEY_PODS, shape="rows", base=base
        )

    catalog = _load(tmp_path, add)

    assert catalog.facts[0].base == base


def _cuts(query: str = "sum(increase(x_cuts_total[{range}]))", **fields: str) -> Any:
    """Make the first fact `prometheus.cuts` with `query`, the base `x_calls_total` and `fields`."""
    return lambda doc: doc["facts"][0].update(
        id="prometheus.cuts", query=query, base="x_calls_total", **fields
    )


def test_a_base_metric_that_the_query_does_not_read_names_the_fact_and_base_reason(
    tmp_path: Path,
) -> None:
    """A probe of another metric makes an empty answer `ok` for a window in which the queried
    metric did not exist (#6612)."""
    text = _refusal(tmp_path, _cuts())

    assert ("prometheus.cuts" in text, "x_calls_total" in text, "`base_reason`" in text) == (
        True,
        True,
        True,
    )


def test_a_base_metric_of_another_metric_with_a_reason_loads(tmp_path: Path) -> None:
    catalog = _load(tmp_path, _cuts(base_reason="The cut counter has no series before a cut."))

    assert (catalog.facts[0].base, catalog.facts[0].base_reason) == (
        "x_calls_total",
        "The cut counter has no series before a cut.",
    )


def test_a_base_metric_inside_a_longer_metric_name_of_the_query_is_refused(
    tmp_path: Path,
) -> None:
    text = _refusal(tmp_path, _cuts("sum(increase(x_calls_total_bucket[{range}]))"))

    assert "prometheus.cuts" in text


def test_a_base_reason_with_no_base_names_the_fact_and_the_field(tmp_path: Path) -> None:
    text = _refusal(tmp_path, lambda doc: doc["facts"][0].update(base_reason="A reason."))

    assert ("prometheus.example" in text, "`base_reason`" in text, "`base`" in text) == (
        True,
        True,
        True,
    )


def test_the_shipped_catalog_scopes_each_rows_fact_that_names_workloads() -> None:
    values = window_placeholders(WINDOW, "example/project", ("devops",))
    catalog = load_catalog()
    grouped = [
        fact
        for fact in catalog.facts
        if fact.shape is Shape.ROWS and WORKLOAD_GROUPING.search(fact.query)
    ]

    unscoped = [
        f"{fact.id} {field}"
        for fact in grouped
        for field, text in (("query", fact.query), ("base", fact.base))
        if text is not None and not POSITIVE_NAMESPACE.search(render_query(text, values))
    ]

    assert (bool(grouped), unscoped) == (True, [])
    filled = [render_query(fact.query, values) for fact in catalog.facts]
    assert [query for query in filled if "{namespaces}" in query] == []


def test_a_first_time_that_is_not_utc_names_the_fact_and_the_field(tmp_path: Path) -> None:
    text = _refusal(
        tmp_path, lambda doc: doc["facts"][0].update(not_before="2026-11-14T22:29:00+01:00")
    )

    assert (
        "prometheus.example" in text,
        "`not_before`" in text,
        "YYYY-MM-DDTHH:MM:SSZ" in text,
    ) == (
        True,
        True,
        True,
    )


def test_a_reason_of_a_missing_series_with_a_base_names_the_fact(tmp_path: Path) -> None:
    """A fact with a base names the base metric in the reason of an empty answer."""

    def add(doc: dict[str, Any]) -> None:
        doc["facts"][0].update(
            base='devops_cli_service_jobs_total{repo="{repo}"}', no_series_reason="A reason."
        )

    text = _refusal(tmp_path, add)

    assert ("prometheus.example" in text, "`no_series_reason`" in text, "`base`" in text) == (
        True,
        True,
        True,
    )


def _stage_items(repo: str, result: str, count: int) -> dict[str, str]:
    """A counter of stage items that adds `count` in the hour to 60m: its first sample in the
    range is 0 and its last is at the end, so `increase` gives `count` with no extrapolation."""
    return {
        "series": f'devops_cli_roadmap_stage_total{{repo="{repo}", result="{result}"}}',
        "values": f"0 0 {count}x59",
    }


@pytest.mark.live("promtool")
def test_the_stage_sli_is_the_share_of_good_stage_item_outcomes_of_the_repository(
    tmp_path: Path,
) -> None:
    """SLO 1 of the stage row counts the outcomes of the stage items (owner decision of
    2026-11-21 on #4692): `staged` and `needs_split` are good, `failed` and `degenerate` are bad,
    and a `skipped` item is not an outcome. 0 is a measured value; no outcome gives no value."""
    hour = ReviewWindow(
        kind=WindowKind.PERIOD,
        id="w",
        base_sha="a" * 40,
        head_sha="b" * 40,
        start=datetime(2026, 11, 21, tzinfo=UTC),
        end=datetime(2026, 11, 21, 1, tzinfo=UTC),
        previous_id=None,
    )
    [fact] = [fact for fact in load_catalog().facts if fact.id == "prometheus.stage_sli"]
    query = render_query(fact.query, window_placeholders(hour, "example/project", NAMESPACES))
    project = "example/project"
    groups = [
        (
            [
                _stage_items(project, "staged", 6),
                _stage_items(project, "needs_split", 2),
                _stage_items(project, "failed", 1),
                _stage_items(project, "degenerate", 1),
                _stage_items(project, "skipped", 5),
                _stage_items("example/other", "failed", 10),
            ],
            [{"labels": "{}", "value": 0.8}],
        ),
        ([_stage_items(project, "failed", 3)], [{"labels": "{}", "value": 0}]),
        ([_stage_items(project, "skipped", 5)], []),
    ]
    tests = [
        {
            "name": f"stage items {index}",
            "interval": "1m",
            "input_series": series,
            "promql_expr_test": [{"expr": query, "eval_time": "60m", "exp_samples": samples}],
        }
        for index, (series, samples) in enumerate(groups)
    ]
    unit_tests = tmp_path / "stage_sli.yaml"
    unit_tests.write_text(yaml.safe_dump({"tests": tests}, sort_keys=False), encoding="utf-8")

    result = promtool("test", "rules", unit_tests)

    assert result.returncode == 0, result.stdout + result.stderr


HOUR = ReviewWindow(
    kind=WindowKind.PERIOD,
    id="w",
    base_sha="a" * 40,
    head_sha="b" * 40,
    start=datetime(1970, 1, 1, 1, tzinfo=UTC),
    end=datetime(1970, 1, 1, 2, tzinfo=UTC),
    previous_id=None,
)


def _labels(metric: str, workload: str, repo: str, workflow: str | None = None) -> dict[str, str]:
    """The labels `roadmap.devops-cli/owner` and `roadmap.devops-cli/repo` of the Job or pod
    `workload` of `repo`, as kube-state-metrics exports them in each minute of the test. A pod of
    the Argo Workflow `workflow` also holds the Workflow pod label."""
    owner, _, name = repo.partition("/")
    key = "job_name" if metric == "kube_job_labels" else "pod"
    workflow_label = f', label_workflows_argoproj_io_workflow="{workflow}"' if workflow else ""
    labels = (
        f'namespace="devops", {key}="{workload}", label_roadmap_devops_cli_owner="{owner}", '
        f'label_roadmap_devops_cli_repo="{name}"{workflow_label}'
    )
    return {"series": f"{metric}{{{labels}}}", "values": "1x120"}


def _promtool_cases(
    tmp_path: Path, fact_id: str, groups: list[tuple[list[dict[str, str]], list[Any]]]
) -> str:
    """The promtool result of the query of the shipped fact `fact_id` for `example/project` in
    the hour to the minute 120, on each group of input series, with the expected samples."""
    [fact] = [fact for fact in load_catalog().facts if fact.id == fact_id]
    query = render_query(fact.query, window_placeholders(HOUR, "example/project", NAMESPACES))
    tests = [
        {
            "name": f"{fact_id} {index}",
            "interval": "1m",
            "input_series": series,
            "promql_expr_test": [{"expr": query, "eval_time": "120m", "exp_samples": samples}],
        }
        for index, (series, samples) in enumerate(groups)
    ]
    unit_tests = tmp_path / "cases.yaml"
    unit_tests.write_text(yaml.safe_dump({"tests": tests}, sort_keys=False), encoding="utf-8")
    result = promtool("test", "rules", unit_tests)
    return "" if result.returncode == 0 else result.stdout + result.stderr


def _job_start(name: str, started: int, first_minute: int) -> dict[str, str]:
    """The start time gauge of the Job `name` that started at `started` (Unix seconds), as
    kube-state-metrics gives it from `first_minute` to the minute 120: the series stays after the
    Job ends, for the `ttlSecondsAfterFinished` of the Job."""
    return {
        "series": f'kube_job_status_start_time{{namespace="devops", job_name="{name}"}}',
        "values": " ".join(["_"] * first_minute + [str(started)] * (121 - first_minute)),
    }


def _pod_start(pod: str, started: int) -> dict[str, str]:
    """The start time gauge of the pod `pod` that started at `started` (Unix seconds), as
    kube-state-metrics gives it in each minute of the test."""
    return {
        "series": f'kube_pod_start_time{{namespace="devops", pod="{pod}"}}',
        "values": f"{started}x121",
    }


# The three ordered step pods of each implement Workflow
# (k8s/devops/workflowtemplate-roadmap-implement.yaml).
WORKFLOW_STEPS = ("prepare", "agent", "publish")


def _workflow_pods(workflow: str, repo: str, started: int) -> list[dict[str, str]]:
    """The start time gauge and the labels of the three step pods of the implement Workflow
    `workflow` of `repo`, which started at `started` (Unix seconds)."""
    return [
        series
        for step in WORKFLOW_STEPS
        for series in (
            _pod_start(f"{workflow}-{step}", started),
            _labels("kube_pod_labels", f"{workflow}-{step}", repo, workflow),
        )
    ]


@pytest.mark.live("promtool")
def test_the_runner_jobs_started_are_the_implement_workflows_of_the_repository_in_the_window(
    tmp_path: Path,
) -> None:
    """`prometheus.runner_jobs_started` counts the implement Workflows of the repository that
    start in the window, by the Workflow pod label and the pod labels (#10906). Each Workflow has
    three step pods, which count once. A Workflow that started before the window still has its
    step pod series in it, so a count of the step pods would count it too. A Workflow of another
    repository and a stage Workflow do not count."""
    before = "devops-cli-implement-project-11-aaaaaa"
    inside = "devops-cli-implement-project-12-bbbbbb"
    other = "devops-cli-implement-project-13-cccccc"
    stage = "devops-cli-stage-project-14-dddddd"
    before_series = _workflow_pods(before, "example/project", 1800)
    groups: list[tuple[list[dict[str, str]], list[Any]]] = [
        (
            [
                *before_series,
                *_workflow_pods(inside, "example/project", 5400),
                *_workflow_pods(other, "other/project", 5400),
                *_workflow_pods(stage, "example/project", 5400),
            ],
            [{"labels": "{}", "value": 1}],
        ),
        (before_series, []),
    ]

    assert _promtool_cases(tmp_path, "prometheus.runner_jobs_started", groups) == ""


def _service_report(repo: str) -> dict[str, str]:
    """The counter of the implement Jobs that the Service reported for `repo`: 0 at the window
    start and 1 at the window end, so `increase` gives 1 for the hour."""
    return {
        "series": f'devops_cli_service_implement_jobs_total{{repo="{repo}"}}',
        "values": "0x61 1x60",
    }


@pytest.mark.live("promtool")
def test_the_runner_jobs_disagreement_compares_two_counts_of_implement_runs(
    tmp_path: Path,
) -> None:
    """The `runner_jobs` disagreement pairs the Service implement counter with the Workflow count
    of the repository, and each counts an implement run once (#10906)."""
    [pair] = [pair for pair in load_catalog().disagreements if pair.id == "runner_jobs"]

    assert (pair.left, pair.right, pair.tolerance) == (
        "prometheus.implement_runner_jobs",
        "prometheus.runner_jobs_started",
        0.1,
    )
    series = [
        _service_report("example/project"),
        *_workflow_pods("devops-cli-implement-project-12-bbbbbb", "example/project", 5400),
    ]
    expected: list[Any] = [{"labels": "{}", "value": 1}]
    for fact_id in (pair.left, pair.right):
        assert _promtool_cases(tmp_path, fact_id, [(series, expected)]) == "", fact_id


def _row_pod(metric: str, pod: str, first_minute: int, **labels: str) -> dict[str, str]:
    """A counter of one sweep pod of `example/project`: 0 at `first_minute`, 1 one minute later,
    and then no sample, because the pod ends (#11126)."""
    text = "".join(f', {key}="{value}"' for key, value in labels.items())
    return {
        "series": f'{metric}{{job="roadmap-sweep", instance="{pod}", repo="example/project"{text}}}',
        "values": f"_x{first_minute} 0 1",
    }


@pytest.mark.live("promtool")
@pytest.mark.parametrize(
    ("fact_id", "metric", "labels"),
    [
        (
            "prometheus.implement_failures",
            "devops_cli_service_implement_failures_total",
            {"class": "test"},
        ),
        (
            "prometheus.stage_successes",
            "devops_cli_service_jobs_total",
            {"row": "stage", "result": "success", "severity": "ok", "class": "none"},
        ),
    ],
)
def test_two_sweep_pods_that_each_count_one_event_give_two(
    tmp_path: Path, fact_id: str, metric: str, labels: dict[str, str]
) -> None:
    """Each pod sends 0 and 1 and ends. A bare range gives 1.5 for each pod, so 3 (#11126)."""
    pods = [
        _row_pod(metric, "roadmap-sweep-a", 70, **labels),
        _row_pod(metric, "roadmap-sweep-b", 90, **labels),
    ]

    assert _promtool_cases(tmp_path, fact_id, [(pods, [{"labels": "{}", "value": 2}])]) == ""


@pytest.mark.live("promtool")
@pytest.mark.parametrize(
    ("fact_id", "labels"),
    [
        ("prometheus.service_slo1", "{}"),
        ("prometheus.service_rows_below_objective", '{row="refine"}'),
    ],
)
def test_a_row_with_only_errors_has_the_ratio_zero(
    tmp_path: Path, fact_id: str, labels: str
) -> None:
    """A row that no pod counted as a success has no series with `result="success"`, and its
    ratio is 0, not a missing value (#11126)."""
    counts = {"row": "refine", "result": "error", "severity": "handled_error", "class": "network"}
    pods = [_row_pod("devops_cli_service_jobs_total", "roadmap-sweep-a", 70, **counts)]

    assert _promtool_cases(tmp_path, fact_id, [(pods, [{"labels": labels, "value": 0}])]) == ""


def test_each_shipped_query_of_the_job_and_stage_counters_reads_the_row_pods() -> None:
    """Each filled query and each filled base of the 2 counters selects the two jobs of the row
    pods and no container: no Service pod counts them (#11126)."""
    placeholders = window_placeholders(HOUR, "example/project", NAMESPACES)
    selectors = {
        (fact.id, matchers)
        for fact in load_catalog().facts
        for text in (fact.query, fact.base or "")
        for matchers in re.findall(
            r"devops_cli_service_(?:stage_)?jobs_total\{([^{}]*)\}",
            render_query(text, placeholders),
        )
    }

    assert len({fact_id for fact_id, _ in selectors}) == 11
    assert [
        fact_id
        for fact_id, matchers in sorted(selectors)
        if 'job=~"roadmap-sweep|roadmap-metrics"' not in matchers or "container" in matchers
    ] == []


def _job_times(name: str, started: int, completed: int) -> list[dict[str, str]]:
    """The start time and the completion time gauges of the Job `name` in each minute of the test;
    kube-state-metrics gives 0 as completion time while the Job has no end."""
    return [
        {
            "series": f'kube_job_status_start_time{{namespace="devops", job_name="{name}"}}',
            "values": f"{started}x121",
        },
        {
            "series": f'kube_job_status_completion_time{{namespace="devops", job_name="{name}"}}',
            "values": f"{completed}x121",
        },
    ]


@pytest.mark.live("promtool")
def test_the_runner_jobs_slo2_fact_counts_a_review_job_and_leaves_out_a_failed_job(
    tmp_path: Path,
) -> None:
    """`prometheus.runner_jobs_slo2` counts the runner Jobs of each row of CronJob
    `devops-cli-runner` and the review Jobs `review-<pull>-<head>` of the repository, by the Job
    labels (#10855). It leaves out a Job with no completion time, such as a failed Job, which the
    old query counted as a good event (#10492), and a fast Job of another repository."""
    review = "review-10510-13b33b6562"
    fix_checks = "devops-cli-fix-checks-project-12-abc1234567"
    other_fix_checks = "devops-cli-fix-checks-other-14-abc1234567"
    implement = "devops-cli-implement-project-12-abc1234567"
    failed = {
        "series": f'kube_job_status_failed{{namespace="devops", job_name="{implement}"}}',
        "values": "1x121",
    }
    groups: list[tuple[list[dict[str, str]], list[Any]]] = [
        (
            [
                *_job_times(review, 1000, 5000),
                _labels("kube_job_labels", review, "example/project"),
                *_job_times(fix_checks, 9900, 10400),
                _labels("kube_job_labels", fix_checks, "example/project"),
                *_job_times(other_fix_checks, 9900, 10400),
                _labels("kube_job_labels", other_fix_checks, "example/other"),
            ],
            [{"labels": "{}", "value": 0.5}],
        ),
        (
            [
                *_job_times(implement, 1000, 0),
                _labels("kube_job_labels", implement, "example/project"),
                failed,
            ],
            [],
        ),
    ]

    assert _promtool_cases(tmp_path, "prometheus.runner_jobs_slo2", groups) == ""


def _workflow_container(metric: str, pod: str, container: str, values: str) -> dict[str, str]:
    labels = f'namespace="devops", pod="{pod}", container="{container}"'
    return {"series": f"{metric}{{{labels}}}", "values": values}


# The containers of an implement Workflow pod (docs/CLUSTER.md), and the containers that the
# implement Jobs had before #3105.
WORKFLOW_CONTAINERS = ("main", "wait", "supervisor", "gateway-proxy")
OLD_RUNNER_CONTAINERS = ("agent", "runner")
# Each runner pod fact, the metric of its query, and the series of a Workflow pod of the
# repository and of a larger Workflow pod of another repository.
RUNNER_POD_FACTS = [
    (
        "prometheus.runner_memory_p90",
        "container_memory_working_set_bytes",
        "100x120",
        "900x120",
        100,
    ),
    (
        "prometheus.runner_cpu_max",
        "container_cpu_usage_seconds_total",
        "0+30x120",
        "0+120x120",
        0.5,
    ),
]


@pytest.mark.live("promtool")
@pytest.mark.parametrize(("fact_id", "metric", "mine", "other", "expected"), RUNNER_POD_FACTS)
@pytest.mark.parametrize("container", WORKFLOW_CONTAINERS)
def test_the_runner_pod_facts_read_the_workflow_containers_of_the_repository(
    tmp_path: Path,
    fact_id: str,
    metric: str,
    mine: str,
    other: str,
    expected: float,
    container: str,
) -> None:
    """The runner pod facts read the containers `main`, `wait`, `supervisor` and `gateway-proxy`
    of the implement Workflow pods of the repository (#10906), and no pod of another
    repository."""
    workflow = "devops-cli-implement-project-1-aaaaaa"
    other_workflow = "devops-cli-implement-other-2-bbbbbb"
    pod = f"{workflow}-agent"
    other_pod = f"{other_workflow}-agent"
    series = [
        _workflow_container(metric, pod, container, mine),
        _labels("kube_pod_labels", pod, "example/project", workflow),
        _workflow_container(metric, other_pod, container, other),
        _labels("kube_pod_labels", other_pod, "example/other", other_workflow),
    ]

    assert (
        _promtool_cases(tmp_path, fact_id, [(series, [{"labels": "{}", "value": expected}])]) == ""
    )


@pytest.mark.live("promtool")
@pytest.mark.parametrize(("fact_id", "metric"), [(fact[0], fact[1]) for fact in RUNNER_POD_FACTS])
@pytest.mark.parametrize("container", OLD_RUNNER_CONTAINERS)
def test_the_runner_pod_facts_read_no_old_runner_container(
    tmp_path: Path, fact_id: str, metric: str, container: str
) -> None:
    """The containers `agent` and `runner` of the old implement Jobs are not in the Workflow pods
    (#10906), so they give no series."""
    workflow = "devops-cli-implement-project-1-aaaaaa"
    pod = f"{workflow}-agent"
    series = [
        _workflow_container(metric, pod, container, "100x120"),
        _labels("kube_pod_labels", pod, "example/project", workflow),
    ]

    assert _promtool_cases(tmp_path, fact_id, [(series, [])]) == ""


def _spend(repo: str) -> dict[str, str]:
    return {"series": f'litellm_spend_metric_total{{repo="{repo}"}}', "values": "0+1x120"}


@pytest.mark.live("promtool")
def test_the_gateway_spend_is_the_spend_of_the_repository(tmp_path: Path) -> None:
    """`prometheus.gateway_spend` leaves out the spend of other repositories and the spend with
    no repository, `repo="None"` (#10855)."""
    series = [_spend("example/project"), _spend("example/other"), _spend("None")]

    assert (
        _promtool_cases(
            tmp_path, "prometheus.gateway_spend", [(series, [{"labels": "{}", "value": 60}])]
        )
        == ""
    )


def test_the_gateway_spend_names_the_repository_and_the_spend_that_it_leaves_out() -> None:
    [fact] = [fact for fact in load_catalog().facts if fact.id == "prometheus.gateway_spend"]

    sent = render_query(fact.query, window_placeholders(WINDOW, "dan-petty/devops-cli", NAMESPACES))

    assert ('repo="dan-petty/devops-cli"' in sent, fact.base) == (
        True,
        'litellm_spend_metric_total{repo!="None"}',
    )
    assert "with no repository" in fact.definition


def _firing_alert(alertname: str, severity: str) -> dict[str, str]:
    """A series of the alert `alertname` that fires in each minute of the test."""
    labels = f'alertname="{alertname}", alertstate="firing", severity="{severity}"'
    return {"series": f"ALERTS{{{labels}}}", "values": "1x120"}


@pytest.mark.live("promtool")
def test_the_firing_series_hours_leave_out_the_watchdog_alert(tmp_path: Path) -> None:
    """Prometheus and kube-prometheus-stack fire `Watchdog` on purpose as a dead man's switch, so
    the fact leaves it out and keeps each other alert (#8174). Each firing series gives 12 samples
    in the 1 hour range at a step of 5 min, so `count_over_time` gives 12, and 12 / 12 is 1."""
    hour = ReviewWindow(
        kind=WindowKind.PERIOD,
        id="w",
        base_sha="a" * 40,
        head_sha="b" * 40,
        start=datetime(1970, 1, 1, 1, tzinfo=UTC),
        end=datetime(1970, 1, 1, 2, tzinfo=UTC),
        previous_id=None,
    )
    [fact] = [fact for fact in load_catalog().facts if fact.id == "prometheus.alerts_firing_hours"]
    query = render_query(fact.query, window_placeholders(hour, "example/project", NAMESPACES))
    series = [
        _firing_alert("Watchdog", "warning"),
        _firing_alert("HighLatency", "warning"),
    ]
    expected = [{"labels": '{alertname="HighLatency"}', "value": 1}]
    unit_tests = tmp_path / "alerts_firing_hours.yaml"
    unit_tests.write_text(
        yaml.safe_dump(
            {
                "tests": [
                    {
                        "name": "firing series-hours",
                        "interval": "1m",
                        "input_series": series,
                        "promql_expr_test": [
                            {"expr": query, "eval_time": "60m", "exp_samples": expected}
                        ],
                    }
                ]
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )

    result = promtool("test", "rules", unit_tests)

    assert result.returncode == 0, result.stdout + result.stderr


def test_the_shipped_catalog_omits_the_spend_disagreement_pair_and_keeps_both_spend_facts() -> None:
    """The shipped catalog removes `spend` and keeps both spend facts separate (#6660)."""
    catalog = load_catalog()
    assert "spend" not in {pair.id for pair in catalog.disagreements}
    assert {"prometheus.cli_spend", "prometheus.gateway_spend"} <= {
        fact.id for fact in catalog.facts
    }


def _terminated(metric: str, namespace: str, container: str, reason: str) -> dict[str, str]:
    """A series of a container that is in the end state `reason` in each minute of the test."""
    labels = f'namespace="{namespace}", pod="p-{container}", container="{container}"'
    return {
        "series": f'{metric}{{{labels}, reason="{reason}"}}',
        "values": "1x120",
    }


@pytest.mark.live("promtool")
def test_the_oom_kills_fact_reads_init_containers_and_restarted_containers_of_namespace_devops(
    tmp_path: Path,
) -> None:
    """The container `agent` of a runner Job is an init container, and kube-state-metrics gives
    no `kube_pod_container_status_last_terminated_reason` series for an init container, so the
    fact reads the end state of both kinds (#8213). A container that restarted, such as `service`,
    is running at the sample and has only the last end reason. A container of another namespace
    is not in the answer."""
    hour = ReviewWindow(
        kind=WindowKind.PERIOD,
        id="w",
        base_sha="a" * 40,
        head_sha="b" * 40,
        start=datetime(1970, 1, 1, 1, tzinfo=UTC),
        end=datetime(1970, 1, 1, 2, tzinfo=UTC),
        previous_id=None,
    )
    [fact] = [fact for fact in load_catalog().facts if fact.id == "prometheus.oom_kills_devops"]
    query = render_query(fact.query, window_placeholders(hour, "example/project", NAMESPACES))
    init = "kube_pod_init_container_status_terminated_reason"
    app = "kube_pod_container_status_terminated_reason"
    last = "kube_pod_container_status_last_terminated_reason"
    series = [
        _terminated(init, "devops", "agent", "OOMKilled"),
        _terminated(last, "devops", "service", "OOMKilled"),
        _terminated(last, "other", "service", "Error"),
        _terminated(app, "devops", "publish", "Completed"),
        _terminated(app, "other", "service", "OOMKilled"),
    ]
    expected = [
        {"labels": '{container="agent", namespace="devops", reason="OOMKilled"}', "value": 1},
        {"labels": '{container="publish", namespace="devops", reason="Completed"}', "value": 1},
        {"labels": '{container="service", namespace="devops", reason="OOMKilled"}', "value": 1},
    ]
    unit_tests = tmp_path / "oom_kills.yaml"
    unit_tests.write_text(
        yaml.safe_dump(
            {
                "tests": [
                    {
                        "name": "oom kills",
                        "interval": "1m",
                        "input_series": series,
                        "promql_expr_test": [
                            {"expr": query, "eval_time": "120m", "exp_samples": expected}
                        ],
                    }
                ]
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )

    result = promtool("test", "rules", unit_tests)

    assert result.returncode == 0, result.stdout + result.stderr


def test_catalog_colors_assign_each_entity_a_series_role(tmp_path: Path) -> None:
    """The shipped catalog assigns each entity a role of `COLOR_ROLES` and refuses unknown roles."""
    catalog = load_catalog()

    assert catalog.colors == {
        "roadmap-service": "cat.1",
        "github": "cat.2",
        "prometheus": "cat.3",
    }
    assert set(catalog.colors.values()) <= set(COLOR_ROLES)

    reason = _refusal(tmp_path, lambda doc: doc.__setitem__("colors", {"github": "cat.9"}))
    assert "colors" in reason


def test_shipped_catalog_issue_lead_time_percentiles_exclusions_and_empty_window() -> None:
    """The shipped catalog gives `listing.issue_lead_time_p50` and `listing.issue_lead_time_p85`
    by nearest rank over completed issues in the window, leaves out `not_planned`, pull requests
    and out-of-window closes, gives no value for an empty window, and matches the Python
    nearest-rank helper (#9702)."""
    import json
    from datetime import timedelta

    import jq

    from devops_cli.github.metrics import nearest_rank_percentile

    catalog = load_catalog()
    facts = {fact.id: fact for fact in catalog.facts}
    p50_fact = facts["listing.issue_lead_time_p50"]
    p85_fact = facts["listing.issue_lead_time_p85"]

    for fact in (p50_fact, p85_fact):
        assert (fact.reader, fact.section, fact.query, fact.unit) == (
            "listing",
            "activity",
            "repos/{repo}/issues?state=all",
            "h",
        )
        assert fact.value is not None
        assert fact.n is not None

    close_time = WINDOW.end - timedelta(hours=1)
    completed = [
        {
            "number": hours,
            "pull_request": False,
            "state": "closed",
            "state_reason": "completed",
            "created_at": (close_time - timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "closed_at": close_time.strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
        for hours in range(1, 21)
    ]
    excluded = [
        {
            "number": 101,
            "pull_request": False,
            "state": "closed",
            "state_reason": "not_planned",
            "created_at": (close_time - timedelta(hours=100)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "closed_at": close_time.strftime("%Y-%m-%dT%H:%M:%SZ"),
        },
        {
            "number": 102,
            "pull_request": True,
            "state": "closed",
            "state_reason": "completed",
            "created_at": (close_time - timedelta(hours=200)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "closed_at": close_time.strftime("%Y-%m-%dT%H:%M:%SZ"),
        },
        {
            "number": 103,
            "pull_request": False,
            "state": "closed",
            "state_reason": "completed",
            "created_at": (WINDOW.start - timedelta(hours=301)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "closed_at": (WINDOW.start - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ"),
        },
    ]
    args = {
        "start": WINDOW.start.timestamp(),
        "end": WINDOW.end.timestamp(),
    }
    payload = json.dumps(completed + excluded)

    p50_val = list(jq.compile(p50_fact.value, args=args).input_text(payload).all())
    p85_val = list(jq.compile(p85_fact.value, args=args).input_text(payload).all())
    p50_n = list(jq.compile(p50_fact.n, args=args).input_text(payload).all())
    p85_n = list(jq.compile(p85_fact.n, args=args).input_text(payload).all())

    assert (p50_val, p85_val, p50_n, p85_n) == ([10.0], [17.0], [20], [20])
    assert nearest_rank_percentile([float(h) for h in range(1, 21)], 85) == p85_val[0]
    assert nearest_rank_percentile([float(h) for h in range(1, 21)], 50) == p50_val[0]
    assert nearest_rank_percentile([], 85) is None

    empty_payload = json.dumps(excluded)
    assert list(jq.compile(p50_fact.value, args=args).input_text(empty_payload).all()) == []
    assert list(jq.compile(p85_fact.value, args=args).input_text(empty_payload).all()) == []
    assert list(jq.compile(p50_fact.n, args=args).input_text(empty_payload).all()) == [0]
    assert list(jq.compile(p85_fact.n, args=args).input_text(empty_payload).all()) == [0]


def test_shipped_catalog_golden_signals_order_units_repo_and_window() -> None:
    """Catalog holds golden-signal facts in DESIGN C12(d) order with units and `{repo}`/`{range}` (#7350)."""
    catalog = load_catalog()
    expected = [
        ("prometheus.service_golden_latency", "s"),
        ("prometheus.service_golden_traffic", "reqps"),
        ("prometheus.service_golden_errors", "percentunit"),
        ("prometheus.service_golden_saturation", "percentunit"),
    ]
    found = [fact for fact in catalog.facts if fact.id.startswith("prometheus.service_golden_")]
    assert [(fact.id, fact.unit) for fact in found] == expected
    for fact in found:
        assert "{repo}" in fact.query
        assert "{range}" in fact.query
        assert "node" not in fact.query
        assert "instance" not in fact.query
        assert fact.reader == "prometheus"


def test_latency_percentiles_enforce_design_c9_sample_sizes() -> None:
    """DESIGN C9 omits p99 when n < 100 and omits p95 when n < 20 (#7350)."""
    from devops_cli.roadmap.project_review.sre_signals import build_latency_percentiles

    small = build_latency_percentiles(
        sample_count=15,
        p50_value=0.4,
        p50_query="q50",
        p95_value=1.2,
        p95_query="q95",
        p99_value=2.5,
        p99_query="q99",
    )
    assert small.p50 is not None
    assert small.p95 is None
    assert "low sample" in small.p95_reason
    assert small.p99 is None
    assert "low sample" in small.p99_reason

    mid = build_latency_percentiles(
        sample_count=50,
        p50_value=0.4,
        p50_query="q50",
        p95_value=1.2,
        p95_query="q95",
        p99_value=2.5,
        p99_query="q99",
    )
    assert mid.p95 is not None
    assert mid.p95.value == pytest.approx(1.2)
    assert mid.p99 is None
    assert "low sample" in mid.p99_reason

    large = build_latency_percentiles(
        sample_count=120,
        p50_value=0.4,
        p50_query="q50",
        p95_value=1.2,
        p95_query="q95",
        p99_value=2.5,
        p99_query="q99",
    )
    assert large.p99 is not None
    assert large.p99.value == pytest.approx(2.5)


def test_shipped_catalog_capacity_facts_and_sre_guideline_toil_sources() -> None:
    """Catalog holds Service capacity use/request/limit facts and `docs/guidelines/sre.md` names
    the three recorded toil sources in place of runbook hand steps (#7350)."""
    from tests.support.paths import REPO_ROOT

    catalog = load_catalog()
    ids = {fact.id for fact in catalog.facts}
    expected_cap = {
        "prometheus.service_capacity_memory_use",
        "prometheus.service_capacity_memory_request",
        "prometheus.service_capacity_memory_limit",
        "prometheus.service_capacity_cpu_use",
        "prometheus.service_capacity_cpu_request",
        "prometheus.service_capacity_cpu_limit",
        "listing.toil_pending_person_steps",
    }
    assert expected_cap <= ids
    for fact in catalog.facts:
        if fact.id in expected_cap:
            assert "node" not in fact.query
            assert "instance" not in fact.query

    sre_doc = (REPO_ROOT / "docs" / "guidelines" / "sre.md").read_text(encoding="utf-8")
    assert "devops roadmap inbox" in sre_doc
    assert "pending_person_count" in sre_doc
    assert "implement: retry" in sre_doc
    assert "hand steps of the runbooks" not in sre_doc


def test_the_shipped_catalog_reads_the_private_gateway() -> None:
    """The review reads the latency and the 5xx share of the Gateway `ingress/private`."""
    queries = {fact.id: fact.query for fact in load_catalog().facts}

    for fact_id in (
        "prometheus.private_ingress_latency_p95",
        "prometheus.private_ingress_5xx_share",
    ):
        assert 'gateway="ingress/private"' in queries.get(fact_id, "")


# The old form of `prometheus.restarts`: a rows fact by namespace on one fixed namespace (#10853).
FIXED_RESTARTS = (
    "sum by (namespace, container) (increase(kube_pod_container_status_restarts_total{"
    'namespace="devops"}[{range}])) > 0'
)


def test_a_rows_fact_with_only_a_literal_namespace_is_refused(tmp_path: Path) -> None:
    """A fixed namespace is not the namespaces of the review, so the row check of the dispatcher
    gives `error` for each review of another repository (#10853)."""

    def add(doc: dict[str, Any]) -> None:
        doc["facts"][0].update(
            id="prometheus.restarts",
            query=FIXED_RESTARTS,
            shape="rows",
            base='kube_pod_container_status_restarts_total{namespace="devops"}',
        )

    text = _refusal(tmp_path, add)

    assert ("prometheus.restarts" in text, "`query`" in text, "`namespace`" in text) == (
        True,
        True,
        True,
    )


def test_a_rows_fact_on_a_fixed_namespace_and_the_namespaces_of_the_review_loads(
    tmp_path: Path,
) -> None:
    """The intersection reads the fixed namespace only in the review that owns it."""
    query = (
        "max by (namespace, container) (max_over_time(container_memory_working_set_bytes{"
        'namespace=~"{namespaces}", namespace="argo-workflows", container!=""}[{range}]))'
    )
    base = (
        'container_memory_working_set_bytes{namespace=~"{namespaces}", namespace="argo-workflows"}'
    )

    def add(doc: dict[str, Any]) -> None:
        doc["facts"][0].update(id="prometheus.argo", query=query, shape="rows", base=base)

    assert _load(tmp_path, add).facts[0].base == base


# A fixed namespace, or a selector whose value names the namespace of a route or a Gateway.
FIXED_NAMESPACE = re.compile(r'\bnamespace\s*=\s*"|(?:route|gateway)="[a-z0-9-]+/')
# The shipped facts on a fixed namespace that read it in every review, and why (#10853).
ALL_REVIEWS = {
    "loki.alternatives_checks": "the line filter holds {repo}",
    "prometheus.ingress_codes": "no namespace label; the definition names the roadmap Service",
    "prometheus.private_ingress_latency_p95": "cluster ingress, like ingress_latency_p95",
    "prometheus.private_ingress_5xx_share": "cluster ingress, like ingress_5xx_share",
}


def test_each_shipped_fact_with_a_fixed_namespace_reads_the_namespaces_of_the_review() -> None:
    """A fact on one fixed namespace reads it only in the review of the repository that owns the
    namespace, else it shows the data of that repository in every report (#10853)."""
    catalog = load_catalog()
    fixed = [
        fact for fact in catalog.facts if FIXED_NAMESPACE.search(f"{fact.query} {fact.base or ''}")
    ]

    unscoped = [
        fact.id for fact in fixed if fact.id not in ALL_REVIEWS and "{namespaces}" not in fact.query
    ]
    unscoped_base = [
        fact.id
        for fact in fixed
        if fact.id not in ALL_REVIEWS and fact.base and "{namespaces}" not in fact.base
    ]
    unexplained = [
        fact.id
        for fact in fixed
        if fact.id in ALL_REVIEWS
        and re.search(r'\bnamespace\s*=\s*"', fact.query)
        and "{repo}" not in fact.query
        and "of all repositories" not in fact.definition
    ]

    assert (unscoped, unscoped_base, unexplained) == ([], [], [])
    assert set(ALL_REVIEWS) <= {fact.id for fact in fixed}


# A runner Job or Workflow pod: the facts on them select the Jobs or pods of the repository by
# their labels.
RUNNER_WORKLOADS = re.compile(
    r"\bkube_job_status_\w+|\bkube_pod_start_time\b|label_workflows_argoproj_io_workflow"
)
# The metrics of the CLI and of the roadmap jobs that have no repo label (#10855).
NO_REPO_LABEL = re.compile(
    r"\b(?:devops_cli_ai_spend_usd_total|devops_cli_roadmap_tool_calls_total"
    r"|devops_cli_roadmap_tool_cuts_total)\b"
)


def test_each_shipped_runner_fact_selects_the_workloads_of_the_repository_by_their_labels() -> None:
    """A runner fact joins the labels `roadmap.devops-cli/owner` and `roadmap.devops-cli/repo` of
    its Jobs or Workflow pods, else it counts the runners of all repositories (#10855)."""
    runner = [
        fact
        for fact in load_catalog().facts
        if RUNNER_WORKLOADS.search(fact.query) and "{namespaces}" not in fact.query
    ]

    unscoped = [
        fact.id
        for fact in runner
        if "{owner_label}" not in fact.query or "{repo_label}" not in fact.query
    ]

    assert unscoped == []
    assert {
        "prometheus.runner_jobs_slo2",
        "prometheus.runner_jobs_started",
        "prometheus.runner_memory_p90",
        "prometheus.runner_cpu_max",
    } <= {fact.id for fact in runner}


def test_each_shipped_fact_on_a_metric_with_no_repo_label_says_that_it_counts_all_repositories() -> (
    None
):
    """The definition is the note of the value in the report, so the reader sees that the value is
    not the value of the repository (#10855)."""
    facts = [fact for fact in load_catalog().facts if NO_REPO_LABEL.search(fact.query)]

    unmarked = [fact.id for fact in facts if "of all repositories" not in fact.definition]

    assert unmarked == []
    assert len(facts) >= 5


def _working_set(namespace: str, container: str) -> dict[str, str]:
    labels = f'namespace="{namespace}", pod="p-{container}", container="{container}"'
    return {"series": f"container_memory_working_set_bytes{{{labels}}}", "values": "100x120"}


@pytest.mark.live("promtool")
@pytest.mark.parametrize(
    ("namespaces", "expected"),
    [
        (NAMESPACES, []),
        (
            ("argo-workflows",),
            [
                {
                    "labels": '{container="controller", namespace="argo-workflows"}',
                    "value": 100,
                }
            ],
        ),
    ],
)
def test_the_argo_workflows_memory_reads_only_in_the_review_that_owns_the_namespace(
    tmp_path: Path, namespaces: tuple[str, ...], expected: list[dict[str, Any]]
) -> None:
    hour = ReviewWindow(
        kind=WindowKind.PERIOD,
        id="w",
        base_sha="a" * 40,
        head_sha="b" * 40,
        start=datetime(1970, 1, 1, 1, tzinfo=UTC),
        end=datetime(1970, 1, 1, 2, tzinfo=UTC),
        previous_id=None,
    )
    [fact] = [f for f in load_catalog().facts if f.id == "prometheus.argo_workflows_memory"]
    query = render_query(fact.query, window_placeholders(hour, "example/project", namespaces))
    series = [_working_set("argo-workflows", "controller"), _working_set("devops", "service")]
    unit_tests = tmp_path / "argo.yaml"
    unit_tests.write_text(
        yaml.safe_dump(
            {
                "tests": [
                    {
                        "name": "argo workflows memory",
                        "interval": "1m",
                        "input_series": series,
                        "promql_expr_test": [
                            {"expr": query, "eval_time": "120m", "exp_samples": expected}
                        ],
                    }
                ]
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )

    result = promtool("test", "rules", unit_tests)

    assert result.returncode == 0, result.stdout + result.stderr
