"""Proof that the Service starts cleanly without the Mattermost provider (#5257)."""

from __future__ import annotations

import pytest
from starlette.testclient import TestClient

from devops_cli.config.constants import WebhookProviderName
from devops_cli.config.env import CREDENTIALS
from devops_cli.k8s.cluster_secrets import CLUSTER_SECRETS
from devops_cli.server.routes.webhooks import WEBHOOK_PROVIDERS
from devops_cli.server.service import create_service_app


@pytest.mark.usefixtures("keyring_store")
def test_service_starts_with_old_mattermost_command_token_env(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Service starts when DEVOPS_CLI_MATTERMOST_COMMAND_TOKEN is set and exposes no /webhooks/mattermost route."""
    monkeypatch.setenv(
        "DEVOPS_CLI_MATTERMOST_COMMAND_TOKEN",
        "https://mattermost.example.com/hooks/legacy-token",
    )
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_REPOS", '["org/repo1"]')
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_GITHUB_APP_APP_ID", "123")
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_GITHUB_APP_INSTALLATION_IDS", '{"org": 456}')
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_GITHUB_APP_SLUG", "devops-cli-service")
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_GITHUB_APP_BOT_LOGIN", "devops-cli-service[bot]")
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY", "test-app-private-key")
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_GITHUB_APP_WEBHOOK_SECRET", "sec1")

    app = create_service_app()
    route_paths = {getattr(route, "path", "") for route in app.routes}
    with TestClient(app) as client:
        response = client.post("/webhooks/mattermost", data={"command": "/roadmap"})

    assert (
        "/webhooks/mattermost" in route_paths,
        response.status_code,
        "mattermost.command_token" in {c.key for c in CREDENTIALS},
        any(
            entry.key == "DEVOPS_CLI_MATTERMOST_COMMAND_TOKEN"
            for secret in CLUSTER_SECRETS
            for entry in secret.entries
        ),
        "mattermost" in {str(name) for name in WebhookProviderName},
        any(str(name) == "mattermost" for name in WEBHOOK_PROVIDERS),
    ) == (False, 404, False, False, False, False)
