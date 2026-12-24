"""Unit tests for Service counter priming and `_created` suppression (#8023, #11126)."""

from __future__ import annotations

from collections.abc import Iterator

import prometheus_client
import pytest
from fastapi.testclient import TestClient
from prometheus_client.parser import text_string_to_metric_families

from devops_cli.config.constants import (
    CONST_SERVICE_METRIC_BUDGET_HOLDS,
    CONST_SERVICE_METRIC_IMPLEMENT_FAILURES,
    CONST_SERVICE_METRIC_TRIGGERS,
)
from devops_cli.config.settings import GitHubAppConfig, ServiceConfig, Settings
from devops_cli.server.counter_series import prime_service_counters
from devops_cli.server.service import create_service_app
from devops_cli.telemetry.metrics import GLOBAL_METRICS

NINE_REPOS = tuple(f"example-org/repo-{index}" for index in range(1, 10))
MAX_PRIMED_SETS_PER_COUNTER = 2_000


@pytest.fixture(autouse=True)
def _reset_metrics() -> Iterator[None]:
    """Keep GLOBAL_METRICS clean before and after each test."""
    GLOBAL_METRICS.reset()
    yield
    GLOBAL_METRICS.reset()


def test_prime_service_counters_starts_only_the_counters_of_the_service() -> None:
    """For 9 repositories, `prime_service_counters` primes the trigger counter and the budget
    hold counter, and no counter that a row pod counts (#11126)."""
    prime_service_counters(NINE_REPOS)

    samples = [
        (sample.name, sample.labels, sample.value)
        for family in GLOBAL_METRICS.registry.collect()
        if family.type == "counter"
        for sample in family.samples
        if not sample.name.endswith("_created")
    ]
    assert {name for name, _labels, _value in samples} == {
        CONST_SERVICE_METRIC_TRIGGERS,
        CONST_SERVICE_METRIC_BUDGET_HOLDS,
    }
    assert {value for _name, _labels, value in samples} == {0.0}
    assert sum(1 for name, _labels, _value in samples if name == CONST_SERVICE_METRIC_TRIGGERS) == (
        2 * len(NINE_REPOS)
    )


def test_prime_service_counters_holds_counter_cardinality_within_budget() -> None:
    """For 9 repositories, no primed counter passes the budget of label sets (#8023)."""
    prime_service_counters(NINE_REPOS)

    over_budget = {
        family.name: sum(
            1
            for sample in family.samples
            if sample.name == family.name.removesuffix("_base") + "_total"
        )
        for family in GLOBAL_METRICS.registry.collect()
        if family.type == "counter"
    }
    assert {
        name: count for name, count in over_budget.items() if count > MAX_PRIMED_SETS_PER_COUNTER
    } == {}


def test_service_metrics_endpoint_exports_no_created_series() -> None:
    """Starting the Service disables prometheus_client `_created` series on `/metrics` (#8023),
    and `/metrics` holds no series of the implement failures counter (#11126)."""
    prometheus_client.enable_created_metrics()
    settings = Settings(
        service=ServiceConfig(
            repos=["example-org/repo-1"],
            github_app=GitHubAppConfig(
                app_id=1001, installation_ids={"example-org": 42}, slug="bot-account"
            ),
        )
    )
    app = create_service_app(settings=settings, webhook_secret="secret-1")

    with TestClient(app) as client:
        response = client.get("/metrics")
    assert response.status_code == 200

    created_lines = [
        line
        for line in response.text.splitlines()
        if line
        and not line.startswith("#")
        and line.split("{", 1)[0].split(" ", 1)[0].endswith("_created")
    ]
    created_samples = [
        sample.name
        for family in text_string_to_metric_families(response.text)
        for sample in family.samples
        if sample.name.endswith("_created")
    ]
    assert (created_lines, created_samples) == ([], [])
    assert CONST_SERVICE_METRIC_IMPLEMENT_FAILURES not in response.text
