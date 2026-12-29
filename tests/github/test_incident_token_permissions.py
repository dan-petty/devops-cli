"""Tests for the incident step GitHub App token permission scope (#9554)."""

from __future__ import annotations

import json
from datetime import timedelta
from typing import TYPE_CHECKING, Any

import pytest

from devops_cli.core.process import github_token
from devops_cli.roadmap.incident import IncidentRunResult
from devops_cli.roadmap.steps import incident as incident_step_module
from devops_cli.roadmap.steps.incident import run_incident_step
from tests.github.test_github_app_identity import (
    MINT,
    _installation_token,
    app_identity,  # noqa: F401
    app_key,  # noqa: F401
)

if TYPE_CHECKING:
    from tests.support.fakes.github import GitHubApiFake

_EXPECTED_INCIDENT_PERMISSIONS = {
    "actions": "read",
    "contents": "write",
    "issues": "write",
    "metadata": "read",
}


def test_incident_token_permissions_constant_holds_only_the_four_permissions() -> None:
    """`CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS` asks for actions read, contents and issues write and metadata read."""
    from devops_cli.config.constants import CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS

    assert CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS == _EXPECTED_INCIDENT_PERMISSIONS


def test_run_incident_step_mints_only_incident_token_permissions(
    config: Any,
    app_identity: GitHubApiFake,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`run_incident_step` scopes its installation token mint to the four incident permissions."""
    config(roadmap={"incident": {"mode": "on"}})
    app_identity.route("POST", MINT, _installation_token("ghs_inc", timedelta(hours=1)))

    def _fake_run_incident_job(*_args: Any, **_kwargs: Any) -> IncidentRunResult:
        assert github_token() == "ghs_inc"
        return IncidentRunResult(mode="on")

    monkeypatch.setattr(incident_step_module, "run_incident_job", _fake_run_incident_job)

    result = run_incident_step("example-org/app", confirm=True)

    assert result.mode == "on"
    mints = [req for req in app_identity.sent if req.method == "POST" and req.url.path == MINT]
    assert mints
    assert all(
        json.loads(req.content)["permissions"] == _EXPECTED_INCIDENT_PERMISSIONS for req in mints
    )
