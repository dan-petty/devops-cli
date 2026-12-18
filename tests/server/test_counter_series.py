"""Unit tests for Service counter priming budget and `_created` suppression (#8023)."""

from __future__ import annotations

from collections.abc import Iterator

import prometheus_client
import pytest
from fastapi.testclient import TestClient
from prometheus_client.parser import text_string_to_metric_families

from devops_cli.config.constants import (
    CONST_SERVICE_METRIC_IDENTITY_REFUSED,
    CONST_SERVICE_METRIC_IMPLEMENT_FAILURES,
)
from devops_cli.config.settings import GitHubAppConfig, ServiceConfig, Settings
from devops_cli.roadmap.failure import FailureClass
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


def test_prime_service_counters_holds_failures_and_counter_cardinality_within_budget() -> None:
    """For 9 repositories, `prime_service_counters` primes one label set for each class and
    repository on the failures counter, and at most 2,000 label sets on every primed counter
    (#8023)."""
    prime_service_counters(NINE_REPOS, identity="bot-account[bot]")

    families = {
        family.name: family
        for family in GLOBAL_METRICS.registry.collect()
        if family.type == "counter"
    }
    failures_family_name = CONST_SERVICE_METRIC_IMPLEMENT_FAILURES.removesuffix("_total")
    assert failures_family_name in families

    failures_samples = [
        sample
        for sample in families[failures_family_name].samples
        if sample.name == CONST_SERVICE_METRIC_IMPLEMENT_FAILURES
    ]
    expected_count = len(FailureClass) * len(NINE_REPOS)
    assert len(failures_samples) == expected_count == 234
    assert {frozenset(sample.labels.keys()) for sample in failures_samples} == {
        frozenset({"class", "repo"})
    }

    over_budget = {}
    for family_name, family in families.items():
        total_name = f"{family_name}_total"
        count = sum(1 for sample in family.samples if sample.name == total_name)
        if count > MAX_PRIMED_SETS_PER_COUNTER:
            over_budget[total_name] = count
    assert over_budget == {}


def test_service_metrics_endpoint_exports_no_created_series() -> None:
    """Starting the Service disables prometheus_client `_created` series on `/metrics` (#8023)."""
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


def test_prime_service_counters_starts_the_identity_refusal_counter_at_zero() -> None:
    """Test first for #9153: `prime_service_counters` creates the identity refusal counter at
    zero for the identity that it is given."""
    prime_service_counters(["example-org/repo-1"], identity="bot-account[bot]")

    samples = [
        (sample.labels, sample.value)
        for family in GLOBAL_METRICS.registry.collect()
        if family.name == CONST_SERVICE_METRIC_IDENTITY_REFUSED.removesuffix("_total")
        for sample in family.samples
        if sample.name == CONST_SERVICE_METRIC_IDENTITY_REFUSED
    ]
    assert samples == [({"identity": "bot-account[bot]"}, 0.0)]


def test_service_metrics_endpoint_serves_the_identity_refusal_counter_at_zero() -> None:
    """Test first for #9153: the Service with the App identity `bot-account[bot]` serves its
    identity refusal counter at zero on `/metrics`."""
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

    samples = [
        (sample.labels, sample.value)
        for family in text_string_to_metric_families(response.text)
        for sample in family.samples
        if sample.name == CONST_SERVICE_METRIC_IDENTITY_REFUSED
    ]
    assert samples == [({"identity": "bot-account[bot]"}, 0.0)]
