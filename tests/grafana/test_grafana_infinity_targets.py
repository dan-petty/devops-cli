"""Tests for Grafana Infinity datasource target validation and Service API list panels (#4597)."""

from __future__ import annotations

import json
from pathlib import Path

from devops_cli.grafana.linter import lint_dashboard
from devops_cli.grafana.schema import Dashboard, Datasource, GridPos, Panel, Target

_TELEMETRY_DASHBOARD = Path("k8s/devops/dashboards/roadmap-service-telemetry.json")


def _infinity_dashboard(
    *, url: str | None = "/api/v1/roadmap/claims", root_selector: str | None = "claims"
) -> Dashboard:
    return Dashboard(
        uid="test-infinity",
        title="Test Infinity",
        panels=[
            Panel(
                id=1,
                title="Claims",
                type="table",
                gridPos=GridPos(x=0, y=0, w=12, h=8),
                datasource=Datasource(type="yesoreyeram-infinity-datasource", uid="infinity"),
                targets=[
                    Target(
                        refId="A",
                        datasource=Datasource(
                            type="yesoreyeram-infinity-datasource", uid="infinity"
                        ),
                        url=url,
                        root_selector=root_selector,
                    )
                ],
            )
        ],
    )


def test_valid_infinity_target_passes_lint() -> None:
    """An Infinity target with url and root_selector produces no target error."""
    report = lint_dashboard(_infinity_dashboard())
    errors = [issue for issue in report.issues if issue.severity == "error"]
    assert errors == []


def test_infinity_target_requires_url_and_root_selector() -> None:
    """An Infinity target missing url or root_selector fails dashboard lint."""
    missing_url = lint_dashboard(_infinity_dashboard(url=None)).issues
    missing_root = lint_dashboard(_infinity_dashboard(root_selector="")).issues
    assert any("url" in issue.message.lower() for issue in missing_url if issue.severity == "error")
    assert any(
        "root_selector" in issue.message.lower()
        for issue in missing_root
        if issue.severity == "error"
    )


def test_telemetry_dashboard_has_runs_and_claims_infinity_panels() -> None:
    """`roadmap-service-telemetry.json` includes Runs and Claims Infinity panels matching the API."""
    data = json.loads(_TELEMETRY_DASHBOARD.read_text(encoding="utf-8"))
    infinity_panels = [
        panel for panel in data["panels"] if panel.get("datasource", {}).get("uid") == "infinity"
    ]
    assert len(infinity_panels) == 2

    urls = {panel["targets"][0]["url"] for panel in infinity_panels}
    roots = {panel["targets"][0]["root_selector"] for panel in infinity_panels}
    assert "/api/v1/roadmap/runs?since=${__from:date:iso}" in urls
    assert "/api/v1/roadmap/claims" in urls
    assert roots == {"runs", "claims"}
    for panel in infinity_panels:
        assert panel["type"] == "table"
        assert panel["datasource"]["type"] == "yesoreyeram-infinity-datasource"
        overrides = panel["fieldConfig"]["overrides"]
        links = [
            link["url"]
            for override in overrides
            for prop in override.get("properties", [])
            if prop.get("id") == "links"
            for link in prop.get("value", [])
        ]
        assert any(
            'https://github.com/${__data.fields["repo"]}/issues/${__value.raw}' == u for u in links
        )
