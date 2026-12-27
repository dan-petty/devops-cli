"""The CPU throttling fact reads the pods that count CPU periods on the pod series only (#11819).

Under gVisor the kernel counts the CPU periods of the pod, and the counter of each container stays
at 1 to 4. The query of the shipped fact runs in `promtool` on the two forms of the series.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path

import pytest
import yaml

from devops_cli.roadmap.project_review.catalog import (
    CatalogFact,
    load_catalog,
    render_query,
    window_placeholders,
)
from devops_cli.roadmap.project_review.data import (
    Fact,
    FactStatus,
    ReviewData,
    ReviewWindow,
    WindowKind,
)
from devops_cli.roadmap.project_review.page import render_review_page
from tests.support.promtool import promtool

PERIODS = "container_cpu_cfs_periods_total"
THROTTLED = "container_cpu_cfs_throttled_periods_total"
WINDOW = ReviewWindow(
    kind=WindowKind.PERIOD,
    id="w",
    base_sha="a" * 40,
    head_sha="b" * 40,
    start=datetime(1970, 1, 1, tzinfo=UTC),
    end=datetime(1970, 1, 1, 2, tzinfo=UTC),
    previous_id=None,
)
Series = list[dict[str, str]]


def _series(metric: str, values: str, **labels: str) -> dict[str, str]:
    held = {"namespace": "devops"} | labels
    return {
        "series": f"{metric}{{{', '.join(f'{key}="{value}"' for key, value in held.items())}}}",
        "values": values,
    }


def _counters(pod: str, periods: str, throttled: str, **labels: str) -> Series:
    """The two counters of a container, or of the pod with no `container` label."""
    return [
        _series(PERIODS, periods, pod=pod, **labels),
        _series(THROTTLED, throttled, pod=pod, **labels),
    ]


def _pod_labels(pod: str, **labels: str) -> dict[str, str]:
    return _series("kube_pod_labels", "1x120", pod=pod, **labels)


def _sandbox(pod: str, throttled: int, *, containers: Sequence[str] = ("agent",)) -> Series:
    """A pod under gVisor: 100 periods in a minute on the pod, none on its containers."""
    counted = [
        series
        for name in containers
        for series in _counters(pod, "4x120", "0x120", container=name, id=f"/{pod}/{name}")
    ]
    return [*_counters(pod, "0+100x120", f"0+{throttled}x120", id=f"/{pod}"), *counted]


def _shipped() -> CatalogFact:
    [fact] = [fact for fact in load_catalog().facts if fact.id == "prometheus.cpu_throttling"]
    return fact


def _result(
    tmp_path: Path, series: Series, expected: Mapping[str, float], query: str | None = None
) -> str:
    """The `promtool` errors of `query`, by default the query of the shipped fact, which must give
    the rows `expected`."""
    values = window_placeholders(WINDOW, "example/project", ("devops",))
    query = render_query(query or _shipped().query, values)
    unit_tests = tmp_path / "throttling.yaml"
    unit_tests.write_text(
        yaml.safe_dump(
            {
                "tests": [
                    {
                        "interval": "1m",
                        "input_series": series,
                        "promql_expr_test": [
                            {
                                "expr": query,
                                "eval_time": "120m",
                                "exp_samples": [
                                    {"labels": labels, "value": value}
                                    for labels, value in expected.items()
                                ],
                            }
                        ],
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    result = promtool(
        "test", "rules", "--enable-feature=promql-extended-range-selectors", unit_tests
    )
    return "" if result.returncode == 0 else result.stdout + result.stderr


@pytest.mark.live("promtool")
@pytest.mark.parametrize("containers", [(), ("agent",), ("agent", "proxy", "git")])
def test_a_pod_with_periods_on_the_pod_series_only_has_one_row_with_its_name(
    tmp_path: Path, containers: tuple[str, ...]
) -> None:
    series = [*_sandbox("browser-a", 40, containers=containers), _pod_labels("browser-a")]

    assert _result(tmp_path, series, {'{namespace="devops", workload="browser-a"}': 0.4}) == ""


@pytest.mark.live("promtool")
def test_a_pod_with_no_series_of_its_labels_has_a_row_with_its_name(tmp_path: Path) -> None:
    expected = {'{namespace="devops", workload="browser-a"}': 0.4}

    assert _result(tmp_path, _sandbox("browser-a", 40), expected) == ""


@pytest.mark.live("promtool")
def test_the_pods_of_one_component_have_one_row(tmp_path: Path) -> None:
    """The agent pods of one phase are hundreds in a week. A pod whose labels change has two
    series of its labels, and counts one time."""
    component = {"label_app_kubernetes_io_component": "roadmap-stage"}
    series = [
        *_sandbox("stage-a", 40),
        *_sandbox("stage-b", 60),
        _pod_labels("stage-a", **component),
        _pod_labels("stage-a", label_completed="true", **component),
        _pod_labels("stage-b", **component),
    ]

    assert _result(tmp_path, series, {'{namespace="devops", workload="roadmap-stage"}': 0.5}) == ""


@pytest.mark.live("promtool")
def test_a_pod_whose_containers_count_periods_has_a_row_for_each_container_only(
    tmp_path: Path,
) -> None:
    """The row of the component holds the pod under gVisor only, also when a pod of the same
    component does not run under gVisor."""
    series = [
        *_counters("api-a", "0+100x120", "0+45x120", container="api", id="/1"),
        *_counters("api-a", "0+100x120", "0+30x120", container="proxy", id="/2"),
        *_counters("api-a", "0+200x120", "0+75x120", id="/pod"),
        _pod_labels("api-a", label_app_kubernetes_io_component="api"),
        *_sandbox("api-b", 60),
        _pod_labels("api-b", label_app_kubernetes_io_component="api"),
    ]
    expected = {
        '{container="api", namespace="devops"}': 0.45,
        '{container="proxy", namespace="devops"}': 0.3,
        '{namespace="devops", workload="api"}': 0.6,
    }

    assert _result(tmp_path, series, expected) == ""


@pytest.mark.live("promtool")
@pytest.mark.parametrize(
    ("pod", "containers"),
    [
        pytest.param("_x99 0 600 1100 _x20", ["_x101 900 _x20"], id="a job of two minutes"),
        pytest.param(
            "5000+100x120", ["5000x2 _x118", "_x59 90 _x60"], id="a restart in a long life"
        ),
    ],
)
def test_a_pod_whose_containers_have_one_sample_in_the_window_has_no_row_of_the_pod(
    tmp_path: Path, pod: str, containers: list[str]
) -> None:
    """One sample gives no increase, but the value of the counter shows that the container
    counts its periods."""
    series = [
        *_counters("job-a", pod, pod, id="/pod"),
        *(
            counter
            for index, values in enumerate(containers)
            for counter in _counters("job-a", values, "0x120", container="job", id=f"/{index}")
        ),
    ]

    assert _result(tmp_path, series, {}) == ""


@pytest.mark.live("promtool")
def test_a_pod_with_few_periods_or_at_most_the_limit_of_throttling_has_no_row(
    tmp_path: Path,
) -> None:
    series = [
        *_counters("short-a", "_x115 0+20x4", "_x115 0+15x4", id="/short"),
        *_sandbox("calm-a", 25),
    ]

    assert _result(tmp_path, series, {}) == ""


@pytest.mark.live("promtool")
def test_the_base_counts_the_series_of_the_pods_and_of_the_containers(tmp_path: Path) -> None:
    """The dispatcher reads the base to tell no throttled pod from no data."""
    series = [
        *_sandbox("browser-a", 40),
        *_counters("api-a", "0+100x120", "0+45x120", container="api", id="/1"),
        *_counters("api-a", "0+100x120", "0+45x120", id="/pod"),
    ]
    count = f"count by (container) (last_over_time({_shipped().base}[{{range}}]))"

    assert (
        _result(
            tmp_path, series, {"{}": 2, '{container="agent"}': 1, '{container="api"}': 1}, count
        )
        == ""
    )


def test_the_page_names_a_row_of_a_pod_as_a_row_of_a_container() -> None:
    fact = Fact(
        id="prometheus.cpu_throttling",
        section="kubernetes",
        value=[
            {"labels": {"namespace": "devops", "workload": "roadmap-stage"}, "value": 0.46},
            {"labels": {"namespace": "devops", "container": "api"}, "value": 0.3},
        ],
        unit="ratio",
        n=2,
        source="prometheus",
        query="throttled / periods",
        definition="The CPU throttling.",
        read_at=WINDOW.end,
        status=FactStatus.OK,
    )

    page = render_review_page(ReviewData(repo="example/project", window=WINDOW, facts=[fact]))

    assert "devops/roadmap-stage" in page
    assert "devops/api" in page
    assert "workload=" not in page
    assert page.count("2 CPU-throttled containers or pods") == 2
