"""The ConfigMap changes of the self-improvement section: the count follows the resourceVersion of
the ConfigMap `devops-cli-config` (#10907), and only the review whose namespaces hold `devops`
reads it (#10855)."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from devops_cli.config.settings import Settings, load_settings
from devops_cli.models.prometheus import PrometheusQueryResult, PrometheusSeries
from devops_cli.roadmap.project_review.data import ProjectNamespaces, ReviewWindow, WindowKind
from devops_cli.roadmap.project_review.self_improvement import (
    evaluate_self_improvement,
    planned_self_improvement,
)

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
CONFIGMAP = "kube_configmap_metadata_resource_version"


def _settings() -> Settings:
    settings = load_settings()
    return settings.model_copy(
        update={
            "prometheus": settings.prometheus.model_copy(
                update={"url": "https://prometheus.example.com"}
            ),
            "loki": settings.loki.model_copy(update={"url": None}),
        }
    )


def _review(tmp_path: Path, namespaces: ProjectNamespaces) -> tuple[list[str], list[object]]:
    """The queries that the review sends, and its config change rows. The fixture Prometheus
    answers the ConfigMap query with 3 only for the namespace `devops`, as the intersection of the
    two namespace matchers does."""
    sent: list[str] = []

    def prom(_url: str, _level: object, expr: str, _at: datetime) -> PrometheusQueryResult:
        sent.append(expr)
        if CONFIGMAP in expr and 'namespace=~"devops"' not in expr:
            return PrometheusQueryResult(status="success", series=[])
        value = "3" if CONFIGMAP in expr else str(START.timestamp() - 86400)
        return PrometheusQueryResult(
            status="success", series=[PrometheusSeries(metric={}, value=value)]
        )

    review = evaluate_self_improvement(
        tmp_path,
        "example/project",
        WINDOW,
        _settings(),
        namespaces=namespaces,
        prometheus_fn=prom,
        now=END,
    )
    return sent, list(review.config_changes)


def test_the_review_of_namespace_devops_counts_the_resource_version_changes(
    tmp_path: Path,
) -> None:
    sent, rows = _review(tmp_path, ProjectNamespaces(names=("devops",)))

    [query] = [expr for expr in sent if "configmap=" in expr]
    assert query == (
        f'max(changes({CONFIGMAP}{{namespace="devops", namespace=~"devops", '
        'configmap="devops-cli-config"}[604800s]))'
    )
    assert rows == [{"sha": "live-configmap", "merged_at": END.isoformat(), "changes": 3}]


@pytest.mark.parametrize(
    "namespaces",
    [ProjectNamespaces(names=("homelab-ns",)), ProjectNamespaces(reason="no labels")],
)
def test_a_review_without_namespace_devops_adds_no_config_change(
    tmp_path: Path, namespaces: ProjectNamespaces
) -> None:
    """The intersection gives no series for other namespaces, and with no namespace the review
    sends no ConfigMap read."""
    sent, rows = _review(tmp_path, namespaces)

    queries = [expr for expr in sent if "configmap=" in expr]
    assert queries == [
        f'max(changes({CONFIGMAP}{{namespace="devops", namespace=~"{name}", '
        'configmap="devops-cli-config"}[604800s]))'
        for name in namespaces.names
    ]
    assert rows == []


def test_the_dry_run_plans_the_config_change_read_in_the_namespaces_of_the_review() -> None:
    planned = planned_self_improvement(
        "604800s", _settings(), "example/project", namespaces="devops|llm"
    )

    [target] = [p.target for p in planned if p.target.startswith("self_improvement.config_changes")]
    assert f'{CONFIGMAP}{{namespace="devops", namespace=~"devops|llm",' in target


def test_the_dry_run_names_the_namespace_condition_of_the_config_change_read() -> None:
    """The run sends the read only when the review has namespaces (#10853), and the dry run says
    so."""
    planned = planned_self_improvement(
        "604800s", _settings(), "example/project", namespaces="devops|llm"
    )

    [request] = [p for p in planned if p.target.startswith("self_improvement.config_changes")]
    assert request.condition == "when setting prometheus.url is set and the review has namespaces"
