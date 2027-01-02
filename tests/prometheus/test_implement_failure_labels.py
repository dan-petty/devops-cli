"""The label `class` of `devops_cli_service_implement_failures_total` and of the suspended gauge
`devops_cli_service_job_suspended` (#3476): each value that a panel or an alert rule matches is a
class of the failure taxonomy.

The Service adds 1 to the counter and sets the gauge with the value of `FailureClass`. A panel or
rule that matches a value which the taxonomy does not hold (a class that was renamed, or a typo)
reads no series and shows nothing. The test reads the files of the product base `k8s/devops` and
runs offline.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from typing import Any

import pytest
import yaml

from devops_cli.config.constants import (
    CONST_SERVICE_METRIC_IMPLEMENT_FAILURES,
    CONST_SERVICE_METRIC_JOB_SUSPENDED,
)
from devops_cli.k8s.check import extract_expressions as _expressions
from devops_cli.roadmap.failure import FAILURE_CLASS_VALUES as CLASSES
from devops_cli.roadmap.failure import failure_class_values as class_values
from tests.support.paths import REPO_ROOT

PRODUCT_BASE = REPO_ROOT / "k8s" / "devops"


def _documents() -> Iterator[tuple[str, Any]]:
    for path in sorted(PRODUCT_BASE.rglob("*")):
        name = path.relative_to(REPO_ROOT).as_posix()
        if path.suffix == ".json":
            yield name, json.loads(path.read_text(encoding="utf-8"))
        elif path.suffix in {".yaml", ".yml"}:
            yield name, list(yaml.safe_load_all(path.read_text(encoding="utf-8")))


def test_each_class_value_that_a_panel_or_a_rule_matches_is_a_class_of_the_taxonomy() -> None:
    matched = [
        (name, value)
        for name, document in _documents()
        for expression in _expressions(document)
        for value in class_values(expression)
    ]
    unknown = [f"{name}: {value}" for name, value in matched if value not in CLASSES]

    # With no matcher at all, the search reads the wrong files and the test checks nothing.
    assert (bool(matched), unknown) == (True, [])


@pytest.mark.parametrize(
    ("expression", "values"),
    [
        (f'sum(increase({CONST_SERVICE_METRIC_IMPLEMENT_FAILURES}{{class="oom"}}[1h]))', ["oom"]),
        (
            f'{CONST_SERVICE_METRIC_IMPLEMENT_FAILURES}{{class=~"no_change_in_fix|plan_defects"}}',
            ["no_change_in_fix", "plan_defects"],
        ),
        (f"sum by (class) ({CONST_SERVICE_METRIC_IMPLEMENT_FAILURES})", []),
        (f'{CONST_SERVICE_METRIC_JOB_SUSPENDED}{{class="spend_limit"}}', ["spend_limit"]),
        (f"sum by (class) ({CONST_SERVICE_METRIC_JOB_SUSPENDED})", []),
        ('up{class="other"}', []),
    ],
    ids=["equal", "regex", "grouped-only", "suspended", "suspended-grouped-only", "other-metric"],
)
def test_the_reader_of_the_matchers_finds_each_value_of_the_counter(
    expression: str, values: list[str]
) -> None:
    assert class_values(expression) == values
