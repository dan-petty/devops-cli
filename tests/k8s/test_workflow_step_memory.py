"""The two Workflow steps that came near their memory limit hold the size of the owner rule (#11573).

The rule of 2026-12-19: above 85 % of the limit, request and limit become 1.25 times the 7-day
maximum, rounded up to the next 1 MiB.
"""

from __future__ import annotations

import math
from pathlib import Path

import pytest
import yaml

DEVOPS_DIR = Path(__file__).parents[2] / "k8s" / "devops"


@pytest.mark.parametrize(
    ("file_name", "step", "maximum_mib"),
    [
        ("workflowtemplate-project-review.yaml", "due-review", 953.7),
        ("workflowtemplate-roadmap-metrics.yaml", "metrics", 919.3),
    ],
)
def test_the_step_requests_and_limits_the_memory_of_the_rule(
    file_name: str, step: str, maximum_mib: float
) -> None:
    documents = list(yaml.safe_load_all((DEVOPS_DIR / file_name).read_text(encoding="utf-8")))
    [workflow] = [doc for doc in documents if doc and doc["kind"] == "WorkflowTemplate"]
    [template] = [entry for entry in workflow["spec"]["templates"] if entry["name"] == step]

    resources = template["container"]["resources"]

    size = f"{math.ceil(maximum_mib * 1.25)}Mi"
    assert resources["requests"]["memory"] == size
    assert resources["limits"]["memory"] == size
