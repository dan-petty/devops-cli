"""Start-check and `/healthz` tests for roadmap Service preview mode (#9558)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from devops_cli.config.settings import GitHubAppConfig, ServiceConfig, Settings
from devops_cli.exceptions import ValidationError
from devops_cli.server.service import create_service_app, validate_service_mode


def test_preview_mode_starts_and_serves_healthz_without_github_credentials() -> None:
    """When `service.preview` is true, `validate_service_mode` accepts empty GitHub App
    credentials and webhook secret, and `/healthz` returns 200."""
    settings = Settings(
        service=ServiceConfig(
            repos=["example-org/project"],
            preview=True,
            github_app=GitHubAppConfig(),
        )
    )

    secret = validate_service_mode(settings, raw_webhook_secret="", has_private_key=False)
    assert secret == ""

    grant_called = False

    def fail_if_called() -> None:
        nonlocal grant_called
        grant_called = True

    app = create_service_app(
        settings=settings,
        webhook_secret=secret,
        check_grant=fail_if_called,
    )
    with TestClient(app) as client:
        health = client.get("/healthz")
        ready = client.get("/readyz")

    assert health.status_code == 200
    assert health.json() == {"status": "healthy"}
    assert ready.status_code == 200
    assert ready.json() == {"status": "ready"}
    assert grant_called is False


def test_strict_start_check_refuses_empty_private_key_outside_preview() -> None:
    """With `service.preview` false (default), an empty GitHub App private key raises a settings
    validation error naming the missing private key."""
    settings = Settings(
        service=ServiceConfig(
            repos=["example-org/project"],
            preview=False,
            github_app=GitHubAppConfig(
                app_id=12345,
                installation_ids={"example-org": 67890},
                slug="devops-bot",
            ),
        )
    )

    with pytest.raises(ValidationError) as exc_info:
        validate_service_mode(settings, raw_webhook_secret="whsec_test", has_private_key=False)

    assert "DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY" in str(exc_info.value)


def test_strict_start_check_refuses_empty_webhook_secret_outside_preview() -> None:
    """With `service.preview` false (default), an empty webhook secret raises a settings
    validation error."""
    settings = Settings(
        service=ServiceConfig(
            repos=["example-org/project"],
            preview=False,
            github_app=GitHubAppConfig(
                app_id=12345,
                installation_ids={"example-org": 67890},
                slug="devops-bot",
            ),
        )
    )

    with pytest.raises(ValidationError) as exc_info:
        validate_service_mode(settings, raw_webhook_secret="", has_private_key=True)

    assert "service.github_app.webhook_secret" in str(exc_info.value)


def test_preview_mode_starts_with_an_empty_repos_list() -> None:
    """A preview stack manages no repository, so preview mode accepts an empty `service.repos`
    and the Service is healthy and ready (#10354)."""
    settings = Settings(
        service=ServiceConfig(
            repos=[],
            preview=True,
            github_app=GitHubAppConfig(installation_ids={}, slug="devops-cli-service"),
        )
    )

    secret = validate_service_mode(settings, raw_webhook_secret="", has_private_key=False)
    app = create_service_app(settings=settings, webhook_secret=secret)
    with TestClient(app) as client:
        health = client.get("/healthz")
        ready = client.get("/readyz")

    assert health.status_code == 200
    assert ready.status_code == 200


def test_strict_start_check_refuses_empty_repos_list_outside_preview() -> None:
    """With `service.preview` false (default), an empty `service.repos` raises a settings
    validation error that names the setting."""
    settings = Settings(service=ServiceConfig(repos=[], preview=False))

    with pytest.raises(ValidationError) as exc_info:
        validate_service_mode(settings, raw_webhook_secret="whsec_test", has_private_key=True)

    assert "service.repos" in str(exc_info.value)
