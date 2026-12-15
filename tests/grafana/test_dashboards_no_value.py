"""Tests for counter `noValue` and blocked-panel issue lint rules (#9527)."""

from __future__ import annotations

import json
from pathlib import Path

from typer.testing import CliRunner

from devops_cli.commands.grafana import app as grafana_app
from devops_cli.grafana.linter import _BLOCKED_PANEL_ISSUES, lint_dashboard, load_dashboard
from tests.support.paths import REPO_ROOT

_FIXTURES = REPO_ROOT / "tests" / "fixtures" / "dashboards"


def _lint_json(folder: Path) -> list[dict[str, object]]:
    res = CliRunner().invoke(grafana_app, ["dashboards", "lint", "--json", str(folder)])
    assert res.exit_code == 0, res.output
    payload = json.loads(res.stdout)
    assert len(payload) == 1
    issues: list[dict[str, object]] = payload[0]["issues"]
    return issues


def test_no_value_field_is_read() -> None:
    """`FieldDefaults.no_value` reads `fieldConfig.defaults.noValue` and defaults to `None`."""
    dash = load_dashboard(
        {
            "uid": "u",
            "title": "Demo",
            "panels": [
                {
                    "id": 1,
                    "type": "stat",
                    "title": "With noValue",
                    "fieldConfig": {"defaults": {"noValue": "0"}},
                },
                {
                    "id": 2,
                    "type": "stat",
                    "title": "Without noValue",
                    "fieldConfig": {"defaults": {}},
                },
            ],
        }
    )
    assert dash.panels[0].field_config is not None
    assert dash.panels[0].field_config.defaults.no_value == "0"
    assert dash.panels[1].field_config is not None
    assert dash.panels[1].field_config.defaults.no_value is None


def test_counter_without_no_value() -> None:
    """A counter stat panel without `noValue` produces the counter rule and broad rule warnings."""
    issues = _lint_json(_FIXTURES / "counter_without_no_value")
    assert len(issues) == 2
    assert all(
        issue["severity"] == "warning" and issue["panel"] == "Commands in the range"
        for issue in issues
    )
    messages = [str(issue["message"]) for issue in issues]
    assert any("counts a counter with no noValue" in msg for msg in messages)
    assert any("has a query target and no noValue" in msg for msg in messages)


def test_counter_with_no_value() -> None:
    """Adding `"noValue": "0"` to the counter fixture clears all warnings."""
    payload = json.loads(
        (_FIXTURES / "counter_without_no_value" / "dashboard.json").read_text(encoding="utf-8")
    )
    payload["panels"][0]["fieldConfig"]["defaults"]["noValue"] = "0"
    report = lint_dashboard(load_dashboard(payload))
    assert report.warnings == []


def test_counter_table_without_no_value() -> None:
    """A counter table panel without `No events in range` produces the table rule and broad rule warnings."""
    issues = _lint_json(_FIXTURES / "counter_table_without_no_value")
    assert len(issues) == 2
    assert all(
        issue["severity"] == "warning" and issue["panel"] == "Commands in the range"
        for issue in issues
    )
    messages = [str(issue["message"]) for issue in issues]
    assert any("No events in range" in msg for msg in messages)
    assert any("has a query target and no noValue" in msg for msg in messages)


def test_blocked_panel_without_issue() -> None:
    """A blocked panel whose description omits its blocking issue produces one warning."""
    issues = _lint_json(_FIXTURES / "blocked_panel_without_issue")
    assert len(issues) == 1
    assert issues[0]["severity"] == "warning"
    assert issues[0]["panel"] == "Job grade of the example"
    assert "dan-petty/homelab#293" in str(issues[0]["message"])


def test_blocked_panel_with_issue() -> None:
    """Naming `dan-petty/homelab#293` in the panel description clears all warnings."""
    payload = json.loads(
        (_FIXTURES / "blocked_panel_without_issue" / "dashboard.json").read_text(encoding="utf-8")
    )
    payload["panels"][0]["description"] += " Blocked by dan-petty/homelab#293."
    report = lint_dashboard(load_dashboard(payload))
    assert report.warnings == []


def test_blocked_panel_issues() -> None:
    """`_BLOCKED_PANEL_ISSUES` maps the six `devops_cli:job_*` recording rules to homelab#293."""
    assert _BLOCKED_PANEL_ISSUES == {
        "devops_cli:job_point_grade:grade7d": "dan-petty/homelab#293",
        "devops_cli:job_success_ratio:ratio7d": "dan-petty/homelab#293",
        "devops_cli:job_attempts:sum7d": "dan-petty/homelab#293",
        "devops_cli:job_first_pass_ratio:ratio7d": "dan-petty/homelab#293",
        "devops_cli:job_infra_share:ratio7d": "dan-petty/homelab#293",
        "devops_cli:job_tokens_per_success:ratio7d": "dan-petty/homelab#293",
    }
