"""Webhook refusal tests for roadmap Service preview mode (#9558)."""

from __future__ import annotations

import logging

import pytest
from fastapi.testclient import TestClient

from devops_cli.config.settings import GitHubAppConfig, ServiceConfig, Settings
from devops_cli.server.service import create_service_app


def test_preview_mode_rejects_webhook_with_503_and_logs_warning(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """In preview mode with an empty webhook secret, POST `/webhooks/github` returns HTTP 503
    and logs one WARNING naming the refused webhook."""
    settings = Settings(
        service=ServiceConfig(
            repos=["example-org/project"],
            preview=True,
            github_app=GitHubAppConfig(),
        )
    )
    app = create_service_app(settings=settings, webhook_secret="")

    with (
        caplog.at_level(logging.WARNING, logger="devops_cli.server.routes.webhooks"),
        TestClient(app) as client,
    ):
        response = client.post(
            "/webhooks/github",
            headers={
                "Content-Type": "application/json",
                "X-GitHub-Event": "issues",
                "X-GitHub-Delivery": "preview-delivery-1",
            },
            json={"action": "opened"},
        )

    assert response.status_code == 503
    warnings = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warnings) == 1
    assert "preview" in warnings[0].lower()
    assert "/webhooks/github" in warnings[0]
