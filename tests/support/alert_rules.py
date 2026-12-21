"""The label sets that an alert rule of the product rules selects, for a test that checks that a
process sends those series before the first event (#10779).

`pint` reports `promql/series` with severity `bug` for a rule whose selector matched no series in
the last week, and `PintRuleProblem` fires on it. A counter series of a label set exists only after
the process sends a sample of that label set, so a test of a primed counter reads the selector
of the rule here and asserts that the zero samples match it.
"""

from __future__ import annotations

import re
from typing import Any, Final

import yaml

from tests.support.paths import REPO_ROOT

PRODUCT_RULES_VALUES: Final = (
    REPO_ROOT / "k8s" / "devops" / "monitoring" / "prometheus-rules-values.yaml"
)
# `job` is the OTel service name of the process, which the collector adds; it is no attribute.
_RESOURCE_LABELS: Final[frozenset[str]] = frozenset({"job"})
_EQUAL_MATCHER: Final = re.compile(r'([a-zA-Z_][a-zA-Z0-9_]*)\s*=\s*"([^"]*)"')
_OTHER_MATCHER: Final = re.compile(r'[a-zA-Z_][a-zA-Z0-9_]*\s*(?:!=|=~|!~)\s*"[^"]*"')


def _alert_expression(alert: str) -> str:
    """The expression of the alert `alert` in the product rules."""
    loaded: dict[str, Any] = yaml.safe_load(PRODUCT_RULES_VALUES.read_text(encoding="utf-8"))
    (found,) = [
        str(rule["expr"])
        for rules in loaded["serverFiles"].values()
        for group in (rules or {}).get("groups", ())
        for rule in group.get("rules", ())
        if rule.get("alert") == alert
    ]
    return found


def selected_attributes(alert: str, metric: str) -> list[dict[str, str]]:
    """The `=` matchers of each selector of `metric` in the alert `alert`, without `job`.

    A primed counter covers the selector when one of its zero samples holds each of these
    attributes. A `=~` or `!=` matcher is not read, so the result can only under-state a selector."""
    expression = _alert_expression(alert)
    bodies = re.findall(rf"\b{re.escape(metric)}\{{([^}}]*)\}}", expression)
    if not bodies:
        raise AssertionError(f"alert {alert} reads no selector of {metric}")
    return [
        {
            name: value
            for name, value in _EQUAL_MATCHER.findall(_OTHER_MATCHER.sub("", body))
            if name not in _RESOURCE_LABELS
        }
        for body in bodies
    ]


def uncovered_selectors(
    alert: str, metric: str, primed: list[dict[str, Any]]
) -> list[dict[str, str]]:
    """Each selector of `metric` in `alert` that no primed attribute set matches."""
    return [
        wanted
        for wanted in selected_attributes(alert, metric)
        if not any(wanted.items() <= dict(attributes).items() for attributes in primed)
    ]
