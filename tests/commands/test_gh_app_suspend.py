"""`devops gh app-suspend` and `devops gh app-unsuspend` suspend or unsuspend the Service App (#9004)."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from typing import Any

import httpx2
import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from devops_cli.exceptions.git import GitHubNotFoundError
from devops_cli.github.app_installation import configured_app
from devops_cli.github.rate_limiter import identity_rate_limiter
from devops_cli.github.session import GitHubSession
from tests.support.fakes.github import GitHubApiFake, github_json
from tests.support.fakes.keyring import FakeKeyring

APP_ID = 2002
SLUG = "devops-cli-service"
INSTALLATIONS = {"alice": 101, "bob": 202}
KEYRING_KEY = "service_github_app_private_key"


@pytest.fixture(scope="module")
def service_app_key() -> rsa.RSAPrivateKey:
    """Ephemeral RSA keypair used to sign Service App JWTs in this module."""
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


def _pem(key: rsa.RSAPrivateKey) -> str:
    return key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()


def _configure_service_app(
    config: Callable[..., Any],
    keyring_store: FakeKeyring,
    service_app_key: rsa.RSAPrivateKey,
    *,
    store_key: bool = True,
) -> str:
    pem = _pem(service_app_key)
    config(
        service={
            "github_app": {
                "app_id": APP_ID,
                "installation_ids": INSTALLATIONS,
                "slug": SLUG,
            }
        }
    )
    if store_key:
        keyring_store.values[KEYRING_KEY] = pem
    return pem


def _seed_app_quota(owner: str) -> None:
    identity_rate_limiter(configured_app(owner=owner).ledger_key).update_quota(
        "core", remaining=5000, limit=5000, reset_epoch=time.time() + 600.0
    )


@pytest.mark.parametrize(
    ("subcommand", "method"),
    [("app-suspend", "PUT"), ("app-unsuspend", "DELETE")],
)
def test_dry_run_prints_planned_requests_reads_no_credential_and_sends_nothing(
    config: Callable[..., Any],
    keyring_store: FakeKeyring,
    service_app_key: rsa.RSAPrivateKey,
    refuse_requests: list[str],
    cli: Callable[..., Any],
    subcommand: str,
    method: str,
) -> None:
    """`--dry-run` prints one line per configured installation and makes 0 credential/network calls."""
    _configure_service_app(config, keyring_store, service_app_key, store_key=True)

    result = cli("gh", subcommand, "--dry-run")

    assert (
        result.exit_code,
        refuse_requests,
        keyring_store.reads,
        f"{method} /app/installations/101/suspended" in result.output,
        f"{method} /app/installations/202/suspended" in result.output,
    ) == (0, [], [], True, True), result.output


def test_dry_run_with_owner_filters_to_named_installation(
    config: Callable[..., Any],
    keyring_store: FakeKeyring,
    service_app_key: rsa.RSAPrivateKey,
    refuse_requests: list[str],
    cli: Callable[..., Any],
) -> None:
    """`--owner` narrows the dry-run plan to that owner's installation ID."""
    _configure_service_app(config, keyring_store, service_app_key, store_key=True)

    result = cli("gh", "app-suspend", "--owner", "bob", "--dry-run")

    assert (
        result.exit_code,
        refuse_requests,
        keyring_store.reads,
        "PUT /app/installations/202/suspended" in result.output,
        "/app/installations/101/suspended" in result.output,
    ) == (0, [], [], True, False), result.output


@pytest.mark.parametrize(
    ("subcommand", "expected_method"),
    [("app-suspend", "PUT"), ("app-unsuspend", "DELETE")],
)
def test_fake_session_rest_sends_method_with_app_jwt_and_handles_204(
    config: Callable[..., Any],
    keyring_store: FakeKeyring,
    service_app_key: rsa.RSAPrivateKey,
    no_github_identity: None,
    monkeypatch: pytest.MonkeyPatch,
    cli: Callable[..., Any],
    subcommand: str,
    expected_method: str,
) -> None:
    """Fake `GitHubSession.rest` receives PUT/DELETE with a valid App JWT signed by the keyring key."""
    _configure_service_app(config, keyring_store, service_app_key, store_key=True)
    calls: list[tuple[str, str, dict[str, Any]]] = []

    def fake_rest(
        _self: GitHubSession,
        method: str,
        path: str,
        *,
        accept: str | None = None,
        body: Any = None,
        token: Callable[[], str] | None = None,
    ) -> None:
        assert token is not None
        claims = jwt.decode(token(), service_app_key.public_key(), algorithms=["RS256"])
        calls.append((method, path, claims))
        return None

    monkeypatch.setattr(GitHubSession, "rest", fake_rest)

    result = cli("gh", subcommand)

    assert result.exit_code == 0, result.output
    assert [(m, p) for m, p, _ in calls] == [
        (expected_method, "/app/installations/101/suspended"),
        (expected_method, "/app/installations/202/suspended"),
    ]
    assert all(str(claims["iss"]) == str(APP_ID) for _, _, claims in calls)
    assert "alice" in result.output
    assert "101" in result.output
    assert "bob" in result.output
    assert "202" in result.output


@pytest.mark.parametrize("subcommand", ["app-suspend", "app-unsuspend"])
def test_fake_session_rest_exits_nonzero_naming_installation_id_on_404(
    config: Callable[..., Any],
    keyring_store: FakeKeyring,
    service_app_key: rsa.RSAPrivateKey,
    no_github_identity: None,
    monkeypatch: pytest.MonkeyPatch,
    cli: Callable[..., Any],
    subcommand: str,
) -> None:
    """HTTP 404 returns non-zero and names the missing installation ID."""
    _configure_service_app(config, keyring_store, service_app_key, store_key=True)

    def fake_rest(
        _self: GitHubSession,
        method: str,
        path: str,
        *,
        accept: str | None = None,
        body: Any = None,
        token: Callable[[], str] | None = None,
    ) -> None:
        raise GitHubNotFoundError(f"GitHub has nothing at {method} {path} (HTTP 404)")

    monkeypatch.setattr(GitHubSession, "rest", fake_rest)

    result = cli("gh", subcommand, "--owner", "bob")

    assert (result.exit_code, "202" in result.output) == (1, True), result.output


def test_outputs_and_logs_contain_neither_private_key_nor_jwt(
    config: Callable[..., Any],
    keyring_store: FakeKeyring,
    service_app_key: rsa.RSAPrivateKey,
    github_api: GitHubApiFake,
    caplog: pytest.LogCaptureFixture,
    cli: Callable[..., Any],
) -> None:
    """Real session transport path via `github_api` sends PUT/DELETE and leaks 0 secret bytes."""
    pem = _configure_service_app(config, keyring_store, service_app_key, store_key=True)
    _seed_app_quota("alice")
    issued_tokens: list[str] = []

    def handler(request: httpx2.Request) -> httpx2.Response | None:
        if not request.url.path.endswith("/suspended"):
            return None
        scheme, _, bearer = request.headers.get("authorization", "").partition(" ")
        assert scheme.lower() == "bearer"
        jwt.decode(bearer, service_app_key.public_key(), algorithms=["RS256"])
        issued_tokens.append(bearer)
        return httpx2.Response(204)

    github_api.serve(handler)
    caplog.set_level(logging.DEBUG)

    suspend_res = cli("gh", "app-suspend", "--owner", "alice")
    unsuspend_res = cli("gh", "app-unsuspend", "--owner", "alice")

    assert suspend_res.exit_code == 0, suspend_res.output
    assert unsuspend_res.exit_code == 0, unsuspend_res.output
    assert github_api.requested == [
        "PUT https://api.github.com/app/installations/101/suspended",
        "DELETE https://api.github.com/app/installations/101/suspended",
    ]
    assert len(issued_tokens) == 2

    all_logs = "\n".join(record.getMessage() for record in caplog.records)
    key_header, key_body = pem.splitlines()[0], pem.splitlines()[1]
    for combined in (
        suspend_res.stdout,
        suspend_res.stderr,
        unsuspend_res.stdout,
        unsuspend_res.stderr,
        all_logs,
    ):
        assert key_header not in combined
        assert key_body not in combined
        for tok in issued_tokens:
            assert tok not in combined


def test_http_404_via_github_api_fails_naming_installation_id(
    config: Callable[..., Any],
    keyring_store: FakeKeyring,
    service_app_key: rsa.RSAPrivateKey,
    github_api: GitHubApiFake,
    cli: Callable[..., Any],
) -> None:
    """End-to-end 404 through `GitHubSession.rest` exits non-zero and prints installation ID."""
    _configure_service_app(config, keyring_store, service_app_key, store_key=True)
    _seed_app_quota("alice")
    github_api.route(
        "PUT",
        "/app/installations/101/suspended",
        github_json({"message": "Not Found"}, status=404),
    )

    result = cli("gh", "app-suspend", "--owner", "alice")

    assert (result.exit_code, "101" in result.output) == (1, True), result.output


def test_unknown_owner_fails_without_making_requests(
    config: Callable[..., Any],
    keyring_store: FakeKeyring,
    service_app_key: rsa.RSAPrivateKey,
    refuse_requests: list[str],
    cli: Callable[..., Any],
) -> None:
    """Unknown `--owner` exits non-zero naming the owner and sends no request."""
    _configure_service_app(config, keyring_store, service_app_key, store_key=True)

    result = cli("gh", "app-suspend", "--owner", "carol")

    assert (result.exit_code, "carol" in result.output, refuse_requests) == (
        1,
        True,
        [],
    ), result.output
