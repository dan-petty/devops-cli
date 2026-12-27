"""The lines that a document tells a person to read leave the pod of a sweep (#11846).

A sweep writes no `INFO` record of its modules to the pod log or to the collector, so the row must
write such a line with `log_job_line`.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import replace
from typing import Any

import pytest

from devops_cli.lang import MESSAGES
from devops_cli.roadmap import sweep
from tests.support.fakes.otlp import FakeCollector, plain_attributes
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore

pytestmark = pytest.mark.usefixtures("keyring_store")

REPO = "example-org/app"
OFF = f"The alternatives check of {REPO} is off: {MESSAGES.roadmap.refine_web_off_private}"


def test_a_sweep_says_one_time_a_round_why_the_alternatives_check_is_off(
    cli: Callable[..., Any],
    otlp: FakeCollector,
    config: Callable[..., Any],
    roadmap_store: InMemoryRoadmapStore,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The check is off for a private repository. The alert table of `docs/CLUSTER.md` sends the
    reader to this line. The next sweep comes before the row is due, so it adds no line."""
    config(service={"repos": [REPO]})
    roadmap_store.seed_visibility(is_private=True)
    (row,) = [each for each in sweep.SWEEP_ROWS if each.name == "alternatives"]
    monkeypatch.setattr(sweep, "SWEEP_ROWS", (replace(row, needs_clone=False),))

    result = cli("roadmap", "sweep")
    cli("roadmap", "sweep")

    lines = [json.loads(line) for line in result.stderr.splitlines() if line.startswith("{")]
    assert [(line["message"], line["repo"]) for line in lines] == [(OFF, REPO)]
    assert [
        (record["body"]["stringValue"], plain_attributes(record["attributes"])["repo"])
        for record in otlp.log_records
        if "alternatives check" in record["body"]["stringValue"]
    ] == [(OFF, REPO)]
