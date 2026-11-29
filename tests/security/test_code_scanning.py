"""Tests for single code scanning alert reads (`devops_cli.security.code_scanning`)."""

from __future__ import annotations

from devops_cli.github.session import get_github_session
from devops_cli.security.code_scanning import CodeScanningAlert, read_alert
from tests.support.fakes.github import GitHubApiFake, github_json


def test_read_alert_parses_code_scanning_alert(github_api: GitHubApiFake) -> None:
    """`read_alert` parses alert fields and uppercase severity from the REST response (#7502)."""
    github_api.route(
        "GET",
        "/repos/owner/repo/code-scanning/alerts/12",
        github_json(
            {
                "number": 12,
                "tool": {"name": "Trivy-config"},
                "rule": {
                    "id": "KSV-0014",
                    "description": "Root filesystem should be read only",
                    "security_severity_level": "medium",
                },
                "most_recent_instance": {"location": {"path": "k8s/app.yaml"}},
            }
        ),
    )

    alert = read_alert(get_github_session(), "owner/repo", 12)

    assert isinstance(alert, CodeScanningAlert)
    assert alert.rule_id == "KSV-0014"
    assert alert.severity == "MEDIUM"
    assert alert.path == "k8s/app.yaml"


def test_read_alert_returns_none_on_not_found(github_api: GitHubApiFake) -> None:
    """`read_alert` returns None when GitHub returns an error status (#7502)."""
    github_api.route(
        "GET",
        "/repos/owner/repo/code-scanning/alerts/404",
        github_json({"message": "Not Found"}, status=404),
    )

    assert read_alert(get_github_session(), "owner/repo", 404) is None
