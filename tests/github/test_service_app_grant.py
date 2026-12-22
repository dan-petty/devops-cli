"""Tests for Service start-up GitHub App installation grant verification (#5252)."""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from typing import Any

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from devops_cli.config.constants import (
    CONST_GITHUB_APP_DRIFT_TOKEN_PERMISSIONS,
    CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS,
    CONST_GITHUB_APP_METRICS_TOKEN_PERMISSIONS,
    CONST_GITHUB_APP_ONBOARD_TOKEN_PERMISSIONS,
    CONST_GITHUB_APP_PAGES_HEALTH_TOKEN_PERMISSIONS,
    CONST_GITHUB_APP_PREPARE_TOKEN_PERMISSIONS,
    CONST_GITHUB_APP_PUBLISH_TOKEN_PERMISSIONS,
    CONST_GITHUB_APP_READ_TOKEN_PERMISSIONS,
    CONST_GITHUB_APP_TASK_TOKEN_PERMISSIONS,
    CONST_GITHUB_APP_TOKEN_PERMISSIONS,
)
from devops_cli.config.settings import GitHubAppConfig, ServiceConfig, Settings
from devops_cli.exceptions import ConfigurationError
from devops_cli.github.app_installation import (
    ROW_TOKEN_PERMISSIONS,
    GitHubApp,
)
from tests.support.fakes.github import GitHubApiFake, github_json

INSTALL_PATH = "/app/installations/42"
MINT_PATH = "/app/installations/42/access_tokens"


@pytest.fixture(scope="module")
def app_pem() -> str:
    """Private RSA PEM for signing App JWTs during tests."""
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()


def _app(app_pem: str) -> GitHubApp:
    return GitHubApp(
        app_id=1001,
        installation_id=42,
        slug="devops-roadmap",
        private_key=app_pem,
    )


def _baseline_permissions() -> dict[str, str]:
    from devops_cli.github.app_installation import required_installation_permissions

    return required_installation_permissions()


def test_permission_sets_hold_eleven_mappings_with_reader_pages_incident_and_task_sets() -> None:
    """The check tuple holds ROW_TOKEN_PERMISSIONS and the ten sets that the Service App mints,
    with the read set of the roadmap-resolve init container (#8884), the set of the
    pages-health step (#8889), the set of the incident step (#9554), and the set of the task profile (#10723)."""
    from devops_cli.github.app_installation import SERVICE_PERMISSION_SETS

    mappings = [mapping for _, mapping in SERVICE_PERMISSION_SETS]
    expected = [
        ROW_TOKEN_PERMISSIONS,
        CONST_GITHUB_APP_TOKEN_PERMISSIONS,
        CONST_GITHUB_APP_METRICS_TOKEN_PERMISSIONS,
        CONST_GITHUB_APP_READ_TOKEN_PERMISSIONS,
        CONST_GITHUB_APP_DRIFT_TOKEN_PERMISSIONS,
        CONST_GITHUB_APP_ONBOARD_TOKEN_PERMISSIONS,
        CONST_GITHUB_APP_PREPARE_TOKEN_PERMISSIONS,
        CONST_GITHUB_APP_PUBLISH_TOKEN_PERMISSIONS,
        CONST_GITHUB_APP_PAGES_HEALTH_TOKEN_PERMISSIONS,
        CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS,
        CONST_GITHUB_APP_TASK_TOKEN_PERMISSIONS,
    ]
    assert len(mappings) == 11
    assert all(m is e for m, e in zip(mappings, expected, strict=True))


def test_read_and_drift_token_sets_ask_for_variables_read() -> None:
    """The read set asks for Variables read, so the drift set that spreads it also does (#10350)."""
    assert CONST_GITHUB_APP_READ_TOKEN_PERMISSIONS["actions_variables"] == "read"
    assert CONST_GITHUB_APP_DRIFT_TOKEN_PERMISSIONS["actions_variables"] == "read"


def test_required_union_takes_highest_level_and_accepts_new_set() -> None:
    """Passing a new permission set raises the required level without editing the check."""
    from devops_cli.github.app_installation import required_installation_permissions

    merged = required_installation_permissions((ROW_TOKEN_PERMISSIONS, {"issues": "write"}))
    assert merged["issues"] == "write"
    assert merged["pull_requests"] == "write"
    assert merged["administration"] == "read"


def test_missing_permission_stops_start_and_names_permission_and_set(
    github_api: GitHubApiFake, app_pem: str
) -> None:
    """Missing a required permission raises ConfigurationError naming permission and set."""
    from devops_cli.github.app_installation import check_installation_grant

    granted = _baseline_permissions()
    granted.pop("administration")
    github_api.route("GET", INSTALL_PATH, github_json({"permissions": granted}))

    with pytest.raises(ConfigurationError) as exc_info:
        check_installation_grant(_app(app_pem))

    message = exc_info.value.message
    assert "administration" in message
    assert "ROW_TOKEN_PERMISSIONS" in message


def test_lower_grant_level_reports_permission_levels_and_sets(
    github_api: GitHubApiFake, app_pem: str
) -> None:
    """Granting read where write is required fails naming permission, levels, and sets."""
    from devops_cli.github.app_installation import check_installation_grant

    granted = _baseline_permissions()
    granted["contents"] = "read"
    github_api.route("GET", INSTALL_PATH, github_json({"permissions": granted}))

    with pytest.raises(ConfigurationError) as exc_info:
        check_installation_grant(_app(app_pem))

    message = exc_info.value.message
    assert "contents" in message
    assert "read" in message
    assert "write" in message
    assert "ROW_TOKEN_PERMISSIONS" in message


def test_failed_installation_read_stops_start_without_exposing_key(
    github_api: GitHubApiFake, app_pem: str
) -> None:
    """An HTTP 401 from GET /app/installations/{id} raises ConfigurationError with path/status."""
    from devops_cli.github.app_installation import check_installation_grant

    github_api.route(
        "GET",
        INSTALL_PATH,
        github_json({"message": "Bad credentials"}, status=401),
    )

    with pytest.raises(ConfigurationError) as exc_info:
        check_installation_grant(_app(app_pem))

    message = exc_info.value.message
    assert INSTALL_PATH in message
    assert "401" in message
    assert app_pem.splitlines()[0] not in message
    assert app_pem not in message


def test_extra_grant_logs_single_warning_and_continues(
    github_api: GitHubApiFake, app_pem: str, caplog: pytest.LogCaptureFixture
) -> None:
    """Extra installation permissions log one sorted warning line and allow startup."""
    from devops_cli.github.app_installation import check_installation_grant

    granted = _baseline_permissions()
    granted["deployments"] = "write"
    github_api.route("GET", INSTALL_PATH, github_json({"permissions": granted}))

    with caplog.at_level(logging.WARNING):
        result = check_installation_grant(_app(app_pem))

    warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warnings) == 1
    assert "deployments" in warnings[0].message
    assert "write" in warnings[0].message
    assert result["deployments"] == "write"


def test_service_start_reads_grant_before_minting_token(
    github_api: GitHubApiFake,
    app_pem: str,
) -> None:
    """The Service start path checks the installation grant before any job mints a token."""
    from devops_cli.github.app_installation import (
        check_installation_grant,
        mint_installation_token,
        required_installation_permissions,
    )
    from devops_cli.server.service import TriggerBatch, create_service_app

    granted = required_installation_permissions()
    github_api.route("GET", INSTALL_PATH, github_json({"permissions": granted}))
    github_api.route(
        "POST",
        MINT_PATH,
        github_json(
            {"token": "ghs_ok", "expires_at": "2099-01-01T00:00:00Z"},
            status=201,
        ),
    )

    app_instance = _app(app_pem)
    settings = Settings(
        service=ServiceConfig(
            repos=["example-org/repo1"],
            github_app=GitHubAppConfig(
                app_id=1001, installation_ids={"example-org": 42}, slug="devops-roadmap"
            ),
        )
    )

    done = threading.Event()

    def sentinel_job(_batch: TriggerBatch) -> None:
        try:
            mint_installation_token(app_instance)
        finally:
            done.set()

    service_app = create_service_app(
        jobs={"intake": sentinel_job},
        settings=settings,
        webhook_secret="secret-1",
        check_grant=lambda: check_installation_grant(app_instance),
    )
    with TestClient(service_app):
        assert github_api.requested == [f"GET https://api.github.com{INSTALL_PATH}"]
        mint_installation_token(app_instance)

    assert github_api.requested == [
        f"GET https://api.github.com{INSTALL_PATH}",
        f"POST https://api.github.com{MINT_PATH}",
    ]


def test_serve_service_runs_grant_check_and_aborts_when_missing(
    cli: Callable[..., Any],
    github_api: GitHubApiFake,
    server_starter: Any,
    keyring_store: Any,
    monkeypatch: pytest.MonkeyPatch,
    app_pem: str,
) -> None:
    """`devops serve --service` checks the installation grant at start and stops on missing grant."""
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_REPOS", '["example-org/repo1"]')
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_GITHUB_APP_APP_ID", "1001")
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_GITHUB_APP_INSTALLATION_IDS", '{"example-org": 42}')
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_GITHUB_APP_SLUG", "devops-roadmap")
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY", app_pem)
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_GITHUB_APP_WEBHOOK_SECRET", "secret-1")

    granted = _baseline_permissions()
    granted.pop("administration")
    github_api.route("GET", INSTALL_PATH, github_json({"permissions": granted}))

    res = cli(["serve", "--service"])
    assert res.exit_code != 0
    assert github_api.requested == [f"GET https://api.github.com{INSTALL_PATH}"]
    assert server_starter.apps == []
