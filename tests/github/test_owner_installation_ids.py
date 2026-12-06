"""Tests for per-owner GitHub App installation ID mapping (#5327)."""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from pydantic import ValidationError

from devops_cli.config.constants import (
    CONST_GH_WEBHOOK_DELIVERY_HEADER,
    CONST_GH_WEBHOOK_EVENT_HEADER,
    CONST_GH_WEBHOOK_SIGNATURE_HEADER,
    CONST_GITHUB_APP_PRIVATE_KEY_ENV,
)
from devops_cli.config.settings import GitHubAppConfig, ServiceConfig, Settings
from devops_cli.core.process import github_token
from devops_cli.exceptions import ConfigurationError
from devops_cli.exceptions import ValidationError as CliValidationError
from devops_cli.github.app_installation import (
    check_installation_grant,
    configured_app,
    required_installation_permissions,
)
from devops_cli.github.rate_limiter import get_github_rate_limiter
from devops_cli.github.session import get_github_session, reset_github_session
from devops_cli.server.service import TriggerBatch, create_service_app, validate_service_mode
from devops_cli.telemetry.repo_context import repo_scope
from tests.support.fakes.github import API, GitHubApiFake, github_json


@pytest.fixture(scope="module")
def app_pem() -> str:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()


def _sign(body: bytes, secret: str) -> str:
    digest = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def _token_response(token: str) -> Any:
    expires_at = (datetime.now(UTC) + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    return github_json({"token": token, "expires_at": expires_at}, status=201)


def test_installation_ids_normalize_case_and_reject_invalid_entries() -> None:
    """Owner keys normalize case-insensitively and invalid owners or IDs fail validation."""
    cfg = GitHubAppConfig(
        app_id=1001,
        installation_ids={"Dan-Petty": 42, "Second-Org": 99},
        slug="devops-roadmap",
    )
    assert cfg.installation_ids == {"dan-petty": 42, "second-org": 99}
    assert cfg.installation_id_for("DAN-PETTY") == 42
    assert cfg.installation_id_for("unknown") is None

    for bad in (
        {"dan-petty": 0},
        {"dan-petty": -1},
        {"dan-petty": True},
        {"bad/owner": 1},
        {".": 1},
        {"Dan-Petty": 1, "dan-petty": 2},
    ):
        with pytest.raises(ValidationError) as exc_info:
            GitHubAppConfig(app_id=1001, installation_ids=bad, slug="devops-roadmap")
        assert exc_info.value.errors()


def test_configured_app_selects_installation_per_owner_scope_and_separates_tokens(
    config: Any,
    github_api: GitHubApiFake,
    monkeypatch: pytest.MonkeyPatch,
    app_pem: str,
) -> None:
    """Workers under different repo owners mint separate tokens, sessions, and ledgers."""
    config(
        service={
            "github_app": {
                "app_id": 1001,
                "installation_ids": {"org-one": 42, "org-two": 99},
                "slug": "devops-roadmap",
            }
        }
    )
    monkeypatch.setenv(CONST_GITHUB_APP_PRIVATE_KEY_ENV, app_pem)
    reset_github_session()

    github_api.route("POST", "/app/installations/42/access_tokens", _token_response("ghs_42"))
    github_api.route("POST", "/app/installations/99/access_tokens", _token_response("ghs_99"))

    with repo_scope("Org-One/app"):
        app_1 = configured_app()
        limiter_1 = get_github_rate_limiter()
        session_1 = get_github_session()
        tok_1 = github_token()

    with repo_scope("org-two/service"):
        app_2 = configured_app()
        limiter_2 = get_github_rate_limiter()
        session_2 = get_github_session()
        tok_2 = github_token()

    assert (app_1.installation_id, app_2.installation_id) == (42, 99)
    assert (tok_1, tok_2) == ("ghs_42", "ghs_99")
    assert session_1 is not session_2
    assert limiter_1 is not limiter_2
    assert github_api.requested == [
        f"POST {API}/app/installations/42/access_tokens",
        f"POST {API}/app/installations/99/access_tokens",
    ]


def test_unknown_owner_refuses_before_http_call(
    config: Any,
    github_api: GitHubApiFake,
    monkeypatch: pytest.MonkeyPatch,
    app_pem: str,
) -> None:
    """A scoped repository whose owner is missing fails closed with zero HTTP calls."""
    config(
        service={
            "github_app": {
                "app_id": 1001,
                "installation_ids": {"org-one": 42},
                "slug": "devops-roadmap",
            }
        }
    )
    monkeypatch.setenv(CONST_GITHUB_APP_PRIVATE_KEY_ENV, app_pem)
    reset_github_session()

    with repo_scope("stranger/repo"):
        with pytest.raises(ConfigurationError) as raised:
            github_token()

    assert "stranger" in raised.value.message
    assert "service.github_app.installation_ids" in raised.value.message
    assert github_api.requested == []


def test_multi_owner_grant_check_reads_every_installation_at_service_start(
    config: Any,
    github_api: GitHubApiFake,
    monkeypatch: pytest.MonkeyPatch,
    app_pem: str,
) -> None:
    """Startup grant check verifies every configured installation in installation_ids."""
    config(
        service={
            "github_app": {
                "app_id": 1001,
                "installation_ids": {"org-one": 42, "org-two": 99},
                "slug": "devops-roadmap",
            }
        }
    )
    monkeypatch.setenv(CONST_GITHUB_APP_PRIVATE_KEY_ENV, app_pem)

    granted = required_installation_permissions()
    insufficient = dict(granted)
    insufficient.pop("administration")
    github_api.route("GET", "/app/installations/42", github_json({"permissions": granted}))
    github_api.route("GET", "/app/installations/99", github_json({"permissions": insufficient}))

    with pytest.raises(ConfigurationError) as raised:
        check_installation_grant()

    assert "/app/installations/99" in raised.value.message
    assert github_api.requested == [
        f"GET {API}/app/installations/42",
        f"GET {API}/app/installations/99",
    ]


def test_webhook_refuses_unknown_installation_id_logs_it_and_starts_no_job(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Signed webhook with an unknown installation.id is refused (403), logged, and dropped."""
    settings = Settings(
        service=ServiceConfig(
            repos=["org-one/repo1"],
            github_app=GitHubAppConfig(
                app_id=1001,
                installation_ids={"org-one": 42},
                slug="devops-roadmap",
            ),
        )
    )
    batches: list[TriggerBatch] = []

    def _record_non_poll(batch: TriggerBatch) -> None:
        if ("poll", "", "") in batch.counts and len(batch.counts) == 1:
            return
        batches.append(batch)

    app = create_service_app(
        jobs={"intake": _record_non_poll},
        settings=settings,
        webhook_secret="secret-1",
    )

    body = json.dumps(
        {
            "action": "opened",
            "installation": {"id": 999},
            "repository": {"full_name": "org-one/repo1"},
            "sender": {"login": "octocat"},
        }
    ).encode("utf-8")

    with caplog.at_level(logging.WARNING), TestClient(app) as client:
        res = client.post(
            "/webhooks/github",
            content=body,
            headers={
                "Content-Type": "application/json",
                CONST_GH_WEBHOOK_EVENT_HEADER: "issues",
                CONST_GH_WEBHOOK_DELIVERY_HEADER: "deliv-unknown-install",
                CONST_GH_WEBHOOK_SIGNATURE_HEADER: _sign(body, "secret-1"),
            },
        )

    assert res.status_code == 403
    assert batches == []
    assert any("999" in rec.getMessage() for rec in caplog.records)


def test_configured_app_with_empty_installation_ids_names_the_overrides_file(
    config: Any,
    github_api: GitHubApiFake,
    monkeypatch: pytest.MonkeyPatch,
    app_pem: str,
) -> None:
    """An empty owner map refuses the token with the setting and the cluster override (#8714)."""
    config(
        service={
            "github_app": {
                "app_id": 1001,
                "installation_ids": {},
                "slug": "devops-roadmap",
            }
        }
    )
    monkeypatch.setenv(CONST_GITHUB_APP_PRIVATE_KEY_ENV, app_pem)
    reset_github_session()

    with pytest.raises(ConfigurationError) as raised:
        configured_app()

    message = raised.value.message
    assert (
        "service.github_app.installation_ids" in message,
        "DEVOPS_CLI_CONFIG_OVERRIDE" in message,
        "devops-cli-config-overrides" in message,
        github_api.requested,
    ) == (True, True, True, [])


def test_validate_service_mode_with_empty_installation_ids_names_the_overrides_file() -> None:
    """An empty owner map refuses the Service start with the setting and the cluster override."""
    settings = Settings(
        service=ServiceConfig(
            repos=["example-org/repo1"],
            github_app=GitHubAppConfig(
                app_id=1001,
                installation_ids={},
                slug="devops-roadmap",
            ),
        )
    )

    with pytest.raises(CliValidationError) as raised:
        validate_service_mode(settings, raw_webhook_secret="secret-1", has_private_key=True)

    message = raised.value.message
    assert (
        "service.github_app.installation_ids" in message,
        "DEVOPS_CLI_CONFIG_OVERRIDE" in message,
        "devops-cli-config-overrides" in message,
    ) == (True, True, True)


def test_validate_service_mode_requires_installation_id_for_every_repo_owner() -> None:
    """Service validation refuses startup if any repo owner lacks an installation ID entry."""
    settings = Settings(
        service=ServiceConfig(
            repos=["org-one/repo1", "org-two/repo2"],
            github_app=GitHubAppConfig(
                app_id=1001,
                installation_ids={"org-one": 42},
                slug="devops-roadmap",
            ),
        )
    )
    with pytest.raises(CliValidationError) as raised:
        validate_service_mode(settings, raw_webhook_secret="secret-1", has_private_key=True)
    assert "org-two" in raised.value.message
