"""The label sets of the Service counters that exist at zero from the start (#3495).

A labelled counter has no series until its first count, and `increase()` loses that first count.
So the Service creates each bounded label set at zero when it starts, before the first scrape of
its `/metrics`. The Service creates only the counters that it counts itself: a roadmap row pod
counts its own series and sends them over OTLP (#11126).
"""

from __future__ import annotations

from collections.abc import Iterable

from devops_cli.config.constants import (
    CONST_SERVICE_METRIC_BUDGET_HOLDS,
    CONST_SERVICE_METRIC_TRIGGERS,
    CONST_SERVICE_SOURCE_POLL,
    CONST_SERVICE_SOURCE_WEBHOOK,
)
from devops_cli.telemetry.metrics import GLOBAL_METRICS

_SERVICE_TRIGGER_SOURCES = (CONST_SERVICE_SOURCE_WEBHOOK, CONST_SERVICE_SOURCE_POLL)
"""The values of the label `source` of a trigger, as the Service enqueues it."""


def prime_service_counters(repos: Iterable[str]) -> None:
    """Create the bounded label sets of the Service counters at zero for the repositories
    `repos`: each repository and source on the trigger counter, and the one series of the budget
    holds, which has no label."""
    repo_names = list(repos)
    GLOBAL_METRICS.prime_counter(
        CONST_SERVICE_METRIC_TRIGGERS,
        (
            {"repo": repo, "source": source}
            for repo in repo_names
            for source in _SERVICE_TRIGGER_SOURCES
        ),
    )
    GLOBAL_METRICS.prime_counter(CONST_SERVICE_METRIC_BUDGET_HOLDS, [{}])
