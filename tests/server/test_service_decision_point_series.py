"""The roadmap Service sends the zero series of the decision counter when it starts (#10779).

The alert `RoadmapServiceDecisionFallbackHigh` reads `devops_cli_decision_point_total` with
`resolver="fallback"`. A label set has a series only after the process sends a sample of it, so
`pint` reported `promql/series` for the rule while no decision fell back. The Service sends a zero
sample of each label set that the registry lists when it starts.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING

from devops_cli.config.settings import GitHubAppConfig, ServiceConfig
from devops_cli.roadmap.decision_registry import REGISTRY
from devops_cli.server.service import ServiceManager
from devops_cli.telemetry.instruments import DECISION_POINT_TOTAL
from devops_cli.telemetry.metrics import GLOBAL_METRICS
from tests.support.alert_rules import uncovered_selectors

if TYPE_CHECKING:
    from tests.support.fakes.otlp import FakeCollector


async def _noop() -> None:
    """A sleep that returns at once: the manager's tick loop never runs in this test."""


def test_a_service_manager_primes_each_label_set_of_the_decision_counter(
    otlp: FakeCollector,
) -> None:
    GLOBAL_METRICS.reset()
    now = datetime(2026, 11, 5, 12, 0, 0, tzinfo=UTC)
    ServiceManager(
        config=ServiceConfig(repos=["example/app"], github_app=GitHubAppConfig(slug="test-bot")),
        webhook_secret="",
        jobs={"status": lambda _batch: None},
        clock=lambda: now,
        sleep_func=lambda _seconds: _noop(),
    )

    primed = otlp.points(DECISION_POINT_TOTAL.name)
    registered = sorted(
        (*labels, 0.0) for name in REGISTRY.names for labels in REGISTRY.point(name).series()
    )
    fallback_points = {a["point"] for a, _ in primed if a["resolver"] == "fallback"}
    assert (
        sorted((a["point"], a["resolver"], a["band"], a["mode"], value) for a, value in primed),
        len(primed),
        fallback_points,
        uncovered_selectors(
            "RoadmapServiceDecisionFallbackHigh",
            DECISION_POINT_TOTAL.name,
            [a for a, _ in primed],
        ),
    ) == (registered, REGISTRY.series_count, set(REGISTRY.names), [])
