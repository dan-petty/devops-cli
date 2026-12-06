"""Consistency check between `openspec/specs/project-metrics-dashboard/spec.md` and
`k8s/devops/dashboards/project-metrics.json` (#8701).
"""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
SPEC_PATH = REPO_ROOT / "openspec" / "specs" / "project-metrics-dashboard" / "spec.md"
DASHBOARD_PATH = REPO_ROOT / "k8s" / "devops" / "dashboards" / "project-metrics.json"

_PANEL_REF_RE = re.compile(r'panels?\s+"([^"]+)"(?:\s+and\s+"([^"]+)")?')
_QUERY_RE = re.compile(r"`([^`\n]*last_over_time\([^`\n]+)`")


def check_dashboard_spec_sync(spec_text: str, dashboard: dict[str, Any]) -> list[str]:
    """Return mismatch descriptions between the project-metrics dashboard spec and JSON."""
    errors: list[str] = []
    panel_titles = {panel["title"] for panel in dashboard.get("panels", []) if "title" in panel}
    panel_exprs = [
        target["expr"]
        for panel in dashboard.get("panels", [])
        for target in panel.get("targets", [])
        if "expr" in target
    ]

    for first, second in _PANEL_REF_RE.findall(spec_text):
        for title in (first, second):
            if title and title not in panel_titles:
                errors.append(f"Spec names missing panel title: {title!r}")

    for query in _QUERY_RE.findall(spec_text):
        if "<metric>" in query or "<service>" in query:
            continue
        if not any(query in expr for expr in panel_exprs):
            errors.append(f"Spec names missing panel query: {query}")

    return sorted(set(errors))


def test_project_metrics_dashboard_spec_matches_dashboard() -> None:
    """Every panel title and concrete PromQL query in the spec matches `project-metrics.json`,
    and gauge panels use `[1h]` rather than `$__range` (#8701)."""
    spec_text = SPEC_PATH.read_text(encoding="utf-8")
    dashboard = json.loads(DASHBOARD_PATH.read_text(encoding="utf-8"))

    assert check_dashboard_spec_sync(spec_text, dashboard) == []
    assert "last_over_time(<metric>[1h])" in spec_text
    assert "[$__range]" not in spec_text
    for expected_title in (
        "Commits & Pull Requests per Release",
        "Items by Release",
        "Items by state",
        "Oldest Item Age by Phase",
        "Inbox Items by Kind",
    ):
        assert expected_title in spec_text


def test_drift_check_fails_when_a_panel_query_is_removed() -> None:
    """Removing a panel query from the dashboard fixture makes `check_dashboard_spec_sync` fail and
    name the missing query (#8701)."""
    spec_text = SPEC_PATH.read_text(encoding="utf-8")
    dashboard = copy.deepcopy(json.loads(DASHBOARD_PATH.read_text(encoding="utf-8")))
    for panel in dashboard["panels"]:
        if panel.get("title") == "Inbox Items by Kind":
            panel["targets"] = []

    errors = check_dashboard_spec_sync(spec_text, dashboard)
    assert any("devops_cli_roadmap_inbox_items" in error for error in errors)


def test_drift_check_fails_when_a_panel_title_is_removed() -> None:
    """Removing a panel title from the dashboard fixture makes `check_dashboard_spec_sync` fail and
    name the missing title (#8701)."""
    spec_text = SPEC_PATH.read_text(encoding="utf-8")
    dashboard = copy.deepcopy(json.loads(DASHBOARD_PATH.read_text(encoding="utf-8")))
    dashboard["panels"] = [
        panel for panel in dashboard["panels"] if panel.get("title") != "Inbox Items by Kind"
    ]

    errors = check_dashboard_spec_sync(spec_text, dashboard)
    assert any("Inbox Items by Kind" in error for error in errors)
