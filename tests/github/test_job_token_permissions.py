"""Tests for per-ServiceRow GitHub App installation token permissions (#5498)."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from devops_cli.exceptions import ConfigurationError
from devops_cli.github.app_installation import (
    ROW_TOKEN_PERMISSIONS,
    GitHubApp,
    mint_row_installation_token,
    row_token_permissions,
)
from devops_cli.github.repo_ref import ServiceRow
from tests.support.fakes.github import GitHubApiFake, github_json

MINT_PATH = "/app/installations/42/access_tokens"


@pytest.fixture(scope="module")
def rsa_pem() -> str:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()


def _app(rsa_pem: str, *, token_repository: str | None = "dan-petty/devops-cli") -> GitHubApp:
    return GitHubApp(
        app_id=1001,
        installation_id=42,
        slug="example-app",
        private_key=rsa_pem,
        token_repository=token_repository,
    )


def test_row_permission_table_covers_every_service_row() -> None:
    """Every `ServiceRow` member has a permission entry; `stage` grants contents/PR/issues write."""
    assert set(ROW_TOKEN_PERMISSIONS) == set(ServiceRow)
    stage_perms = ROW_TOKEN_PERMISSIONS[ServiceRow.STAGE]
    assert (
        stage_perms["contents"],
        stage_perms["pull_requests"],
        stage_perms["issues"],
    ) == ("write", "write", "write")


def test_stage_mint_uses_row_permissions_and_repository(
    github_api: GitHubApiFake, rsa_pem: str
) -> None:
    """`mint_row_installation_token` sends only the row permissions and target repository."""
    expires = (datetime.now(UTC) + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    github_api.route(
        "POST",
        MINT_PATH,
        github_json(
            {"token": "ghs_stage", "expires_at": expires, "permissions": {"contents": "write"}},
            status=201,
        ),
    )

    token, _ = mint_row_installation_token(
        ServiceRow.STAGE,
        app=_app(rsa_pem, token_repository=None),
        repository="dan-petty/other-repo",
    )

    assert (token, len(github_api.sent)) == ("ghs_stage", 1)
    payload = json.loads(github_api.sent[0].content)
    assert payload == {
        "permissions": dict(ROW_TOKEN_PERMISSIONS[ServiceRow.STAGE]),
        "repositories": ["other-repo"],
    }


def test_unknown_row_raises_typed_error_without_request(
    github_api: GitHubApiFake, rsa_pem: str
) -> None:
    """An unknown row raises `ConfigurationError` naming the row and makes no HTTP call."""
    bad_row: Any = "nonexistent-row"
    with pytest.raises(ConfigurationError, match="nonexistent-row"):
        row_token_permissions(bad_row)

    with pytest.raises(ConfigurationError, match="nonexistent-row"):
        mint_row_installation_token(bad_row, app=_app(rsa_pem))
    assert github_api.requested == []


def test_mint_row_installation_token_requires_row_argument(
    github_api: GitHubApiFake, rsa_pem: str
) -> None:
    """Calling `mint_row_installation_token` with no row raises `TypeError` cleanly."""
    fn: Any = mint_row_installation_token
    with pytest.raises(TypeError, match="row"):
        fn(app=_app(rsa_pem))
    assert github_api.requested == []


def test_docs_audit_row_permissions_hold_required_reads_and_issues_write_only() -> None:
    """`ROW_TOKEN_PERMISSIONS[ServiceRow.DOCS_AUDIT]` grants only the 6 expected permissions (#9536)."""
    assert dict(ROW_TOKEN_PERMISSIONS[ServiceRow.DOCS_AUDIT]) == {
        "actions": "read",
        "checks": "read",
        "contents": "read",
        "issues": "write",
        "metadata": "read",
        "pull_requests": "read",
    }
