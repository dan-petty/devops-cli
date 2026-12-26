"""The memory facts of the Service count each container one time (#11793).

The queries run in `promtool`, on the series that a rollout and a container restart leave in the
review window: a restarted container has a second series with another `id`.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import httpx2
import pytest
import yaml

from devops_cli.roadmap.project_review.catalog import (
    load_catalog,
    render_query,
    window_placeholders,
)
from devops_cli.roadmap.project_review.data import ProjectNamespaces, ReviewWindow, WindowKind
from devops_cli.roadmap.project_review.sre import evaluate_sre
from tests.support.fakes.http import WebFake
from tests.support.promtool import promtool

REPO = "example/project"
END = datetime(1970, 1, 1, 2, tzinfo=UTC)
WINDOW = ReviewWindow(
    kind=WindowKind.PERIOD,
    id="w",
    base_sha="a" * 40,
    head_sha="b" * 40,
    start=datetime(1970, 1, 1, tzinfo=UTC),
    end=END,
    previous_id=None,
)


def _series(metric: str, pod: str, values: str, **labels: str) -> dict[str, str]:
    held = {"namespace": "devops", "pod": f"roadmap-service-{pod}", "container": "service"} | labels
    return {
        "series": f"{metric}{{{', '.join(f'{key}="{value}"' for key, value in held.items())}}}",
        "values": values,
    }


# Minute 0 to 30: one pod of the old rollout uses 90. Minute 40 to the end: two pods of the new
# rollout. One of them uses 100, restarts at minute 60 and then uses 80. The other one uses 40.
# So the containers use at most 140 bytes at one time.
INPUT_SERIES = [
    _series("container_memory_working_set_bytes", "old-aaaaa", "90x30", id="/1"),
    _series("container_memory_working_set_bytes", "new-bbbbb", "_x39 100x20", id="/2"),
    _series("container_memory_working_set_bytes", "new-bbbbb", "_x60 80x59", id="/3"),
    _series("container_memory_working_set_bytes", "new-ccccc", "_x39 40x80", id="/4"),
    *(
        _series("kube_pod_container_resource_limits", pod, "_x39 200x80", resource="memory")
        for pod in ("new-bbbbb", "new-ccccc")
    ),
    {
        "series": f'devops_cli_service_jobs_total{{job="roadmap-sweep", repo="{REPO}"}}',
        "values": "0+1x120",
    },
]


def _catalog_queries() -> dict[str, str]:
    values = window_placeholders(WINDOW, REPO, ("devops",))
    queries = {fact.id: render_query(fact.query, values) for fact in load_catalog().facts}
    return {
        "saturation": queries["prometheus.service_golden_saturation"],
        "use": queries["prometheus.service_capacity_memory_use"],
    }


def _sre_queries(web: WebFake, tmp_path: Path) -> dict[str, str]:
    """The queries that the SRE section sends, as its facts name them."""
    data = {
        "resultType": "matrix",
        "result": [{"metric": {}, "values": [[END.timestamp(), "1"]]}],
    }
    web.serve(lambda _request: httpx2.Response(200, json={"status": "success", "data": data}))
    sre = evaluate_sre(
        checkout=tmp_path,
        repo=REPO,
        window=WINDOW,
        prometheus_url="http://prometheus.example.com:9090",
        namespaces=ProjectNamespaces(names=("devops",)),
        slo_dir=tmp_path / "no-slos",
        now=END,
    )
    [saturation] = [fact for fact in sre.golden_signals if fact.signal == "saturation"]
    [memory] = [fact for fact in sre.capacity if fact.resource == "memory"]
    assert memory.use is not None
    return {"saturation": saturation.query, "use": memory.use.query}


@pytest.mark.live("promtool")
@pytest.mark.parametrize("source", ["catalog", "sre"])
def test_a_restart_and_a_rollout_add_no_memory_to_the_service(
    web: WebFake, tmp_path: Path, source: str
) -> None:
    queries = _catalog_queries() if source == "catalog" else _sre_queries(web, tmp_path)
    expected = {"saturation": 0.5, "use": 140}
    unit_tests = tmp_path / "memory.yaml"
    unit_tests.write_text(
        yaml.safe_dump(
            {
                "tests": [
                    {
                        "name": f"service memory of the {source}",
                        "interval": "1m",
                        "input_series": INPUT_SERIES,
                        "promql_expr_test": [
                            {
                                "expr": queries[name],
                                "eval_time": "120m",
                                "exp_samples": [{"labels": "{}", "value": value}],
                            }
                            for name, value in expected.items()
                        ],
                    }
                ]
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )

    result = promtool(
        "test", "rules", "--enable-feature=promql-extended-range-selectors", unit_tests
    )

    assert result.returncode == 0, result.stdout + result.stderr
