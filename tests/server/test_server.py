"""Unit tests for FastAPI REST & OpenAPI service engine."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from devops_cli import __version__
from devops_cli.commands.serve import app as serve_app
from devops_cli.config.constants import (
    CONST_GITHUB_APP_PRIVATE_KEY_ENV,
    CONST_SERVICE_METRICS_PORT,
)
from devops_cli.github.app_installation import required_installation_permissions
from devops_cli.server.app import create_app
from devops_cli.server.json_logs import service_log_config
from tests.support.fakes.github import GitHubApiFake, github_json
from tests.support.fakes.otlp import FakeCollector

pytestmark = pytest.mark.usefixtures("keyring_store")


@pytest.fixture
def runner() -> CliRunner:
    return CliRunner()


@pytest.fixture
def client() -> TestClient:
    """Fixture providing TestClient for FastAPI app."""
    app = create_app()
    return TestClient(app)


def test_root_endpoint(client: TestClient) -> None:
    """Test root endpoint metadata response."""
    response = client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert data["service"] == "DevOps CLI REST API"
    assert data["version"] == __version__
    assert "X-Process-Time" in response.headers
    assert response.headers["X-DevOps-Version"] == __version__


def test_health_endpoints(client: TestClient) -> None:
    """Test /health and /healthz liveness probe endpoints."""
    for path in ["/health", "/healthz"]:
        response = client.get(path)
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"
        assert data["service"] == "devops-cli"
        assert data["version"] == __version__
        assert "uptime_seconds" in data
        assert isinstance(data["uptime_seconds"], int | float)


def test_a_request_span_holds_its_status_code_under_one_name(
    client: TestClient, otlp: FakeCollector
) -> None:
    """The span of a request holds the status code in `http.response.status_code` only: the
    tracer cannot remove a legacy name from a span that started (#9266)."""
    client.get("/health")

    (span,) = [span for span in otlp.spans if span.name == "HTTP GET /health"]
    assert (
        span.attributes.get("http.response.status_code"),
        "http.status_code" in span.attributes,
    ) == ("200", False)


def test_status_endpoint(client: TestClient) -> None:
    """Test /api/v1/status workstation inspection endpoint."""
    response = client.get("/api/v1/status")
    assert response.status_code == 200
    data = response.json()
    assert data["version"] == __version__
    assert "python_version" in data
    assert "platform" in data
    assert "tools" in data
    assert isinstance(data["tools"], dict)
    assert "uv" in data["tools"]
    assert "telemetry_enabled" in data


def test_workspaces_endpoint_with_nested_repos(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test /api/v1/workspaces discovery with direct and nested owner/repo hierarchies."""
    fake_root = tmp_path / "workspace"
    repos_dir = fake_root / "repos"
    owner_a = repos_dir / "owner_a"
    repo_1 = owner_a / "repo_1"
    repo_1.mkdir(parents=True)
    (repo_1 / ".git").mkdir()
    (repo_1 / ".devcontainer").mkdir()
    (repo_1 / "pyproject.toml").write_text("[project]\nname='repo1'", encoding="utf-8")

    direct_repo = repos_dir / "direct_repo"
    direct_repo.mkdir(parents=True)
    (direct_repo / ".git").mkdir()

    monkeypatch.setattr("devops_cli.server.routes.workspace.main_worktree_root", lambda: fake_root)
    response = client.get("/api/v1/workspaces")
    assert response.status_code == 200
    data = response.json()
    assert data["workspace_root"] == str(fake_root.resolve())
    repo_names = [r["name"] for r in data["repositories"]]
    assert "direct_repo" in repo_names
    assert "owner_a/repo_1" in repo_names


def test_config_endpoint_sanitization(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """Test /api/v1/config returns sanitized configuration for all secret keys."""
    monkeypatch.setenv("DEVOPS_CLI_GRAFANA_TOKEN", "FAKE-secret-token-12345")
    monkeypatch.setenv("DEVOPS_CLI_ARGOCD_PASSWORD", "secret_argo_pass")
    monkeypatch.setenv("DEVOPS_CLI_GRAFANA_PASSWORD", "secret_graf_pass")
    response = client.get("/api/v1/config")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert "config" in data
    cfg = data["config"]
    assert "ssh" in cfg
    assert "repos" in cfg
    assert "workspace" in cfg
    assert cfg.get("grafana", {}).get("token") in ("***REDACTED***", None)
    assert cfg.get("argocd", {}).get("password") in ("***REDACTED***", None)
    assert cfg.get("grafana", {}).get("password") in ("***REDACTED***", None)


def test_config_endpoint_redacts_a_loaded_secret(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test /api/v1/config redacts a secret that the loaded configuration holds."""
    config_file = tmp_path / "config.yaml"
    config_file.write_text("valkey:\n  password: secret-value\n", encoding="utf-8")
    monkeypatch.setenv("DEVOPS_CLI_CONFIG", str(config_file))
    response = client.get("/api/v1/config")
    assert response.status_code == 200
    cfg = response.json()["config"]
    assert cfg["valkey"]["password"] == "***REDACTED***"
    assert "secret-value" not in response.text


def test_config_endpoint_reflects_environment_variable(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test /api/v1/config returns the value that an environment variable sets."""
    monkeypatch.setenv("DEVOPS_CLI_AI_MODEL", "example-model")
    response = client.get("/api/v1/config")
    assert response.status_code == 200
    assert response.json()["config"]["ai"]["model"] == "example-model"


def test_config_endpoint_reflects_config_file(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test /api/v1/config returns the value that the config file sets."""
    config_file = tmp_path / "config.yaml"
    config_file.write_text("ai:\n  model: example-model\n", encoding="utf-8")
    monkeypatch.setenv("DEVOPS_CLI_CONFIG", str(config_file))
    response = client.get("/api/v1/config")
    assert response.status_code == 200
    assert response.json()["config"]["ai"]["model"] == "example-model"


def test_config_recursive_redaction_helper() -> None:
    """Test _redact_config_dict handles deeply nested dictionaries and secret options."""
    from devops_cli.server.routes.workspace import _redact_config_dict

    secret_options = frozenset(
        {
            "deeply.nested.secret_field",
            "auth.custom_token",
            "auth.plain_password",
            "auth.nested_auth.api_key",
            "auth.nested_auth.private_key",
        }
    )
    payload = {
        "deeply": {
            "nested": {
                "secret_field": "confidential_value",
                "safe_field": "public_value",
            },
        },
        "auth": {
            "custom_token": "token_123",
            "plain_password": "super_secret_password",
            "nested_auth": {
                "api_key": "nested_api_key_val",
                "private_key": "synthetic_mock_private_key_data",
                "standard_info": "visible",
            },
        },
        "normal": {"name": "app", "version": "1.0"},
        "ai": {"allow_private_network": False},
    }
    redacted = _redact_config_dict(payload, secret_options)
    assert (
        redacted["deeply"]["nested"]["secret_field"],
        redacted["deeply"]["nested"]["safe_field"],
        redacted["auth"]["custom_token"],
        redacted["auth"]["plain_password"],
        redacted["auth"]["nested_auth"]["api_key"],
        redacted["auth"]["nested_auth"]["private_key"],
        redacted["auth"]["nested_auth"]["standard_info"],
        redacted["normal"]["name"],
        redacted["ai"]["allow_private_network"],
    ) == (
        "***REDACTED***",
        "public_value",
        "***REDACTED***",
        "***REDACTED***",
        "***REDACTED***",
        "***REDACTED***",
        "visible",
        "app",
        False,
    )


def test_server_cors_configuration() -> None:
    """Test server CORS middleware uses safe explicit origin list."""
    app = create_app(cors_origins=["https://example.com"])
    custom_client = TestClient(app)
    res = custom_client.options(
        "/",
        headers={
            "Origin": "https://example.com",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert res.headers.get("access-control-allow-origin") == "https://example.com"


def test_workspaces_endpoint_empty_repos(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test /api/v1/workspaces when repos directory does not exist."""
    fake_empty = tmp_path / "empty_workspace"
    fake_empty.mkdir()
    monkeypatch.setattr("devops_cli.server.routes.workspace.main_worktree_root", lambda: fake_empty)
    response = client.get("/api/v1/workspaces")
    assert response.status_code == 200
    data = response.json()
    assert data["repositories"] == []


def test_telemetry_endpoint(client: TestClient) -> None:
    """Test /api/v1/telemetry status endpoint."""
    with patch(
        "devops_cli.telemetry.tracer.OTelTelemetryClient.test_connection",
        return_value=(True, "HTTP 200 OK", 5.0),
    ):
        response = client.get("/api/v1/telemetry")
        assert response.status_code == 200
        data = response.json()
        assert "enabled" in data
        assert "endpoint" in data
        assert data["ping_ok"] is True
        assert data["ping_message"] == "Connected successfully"
        assert data["ping_latency_ms"] == 5.0


def test_metrics_prometheus_endpoint(client: TestClient) -> None:
    """Test /metrics endpoint returns Prometheus formatted text."""
    response = client.get("/metrics")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain")
    text = response.text
    assert "devops_cli_info" in text
    assert "devops_cli_uptime_seconds" in text
    assert "devops_cli_telemetry_enabled" in text


def test_openapi_docs_endpoint(client: TestClient) -> None:
    """Test OpenAPI JSON and Swagger UI endpoints."""
    openapi_res = client.get("/openapi.json")
    assert openapi_res.status_code == 200
    schema = openapi_res.json()
    assert schema["info"]["title"] == "DevOps CLI REST & OpenAPI Service"
    assert schema["info"]["version"] == __version__
    assert "/health" in schema["paths"]
    assert "/api/v1/status" in schema["paths"]

    docs_res = client.get("/docs")
    assert docs_res.status_code == 200
    assert "swagger-ui" in docs_res.text.lower()


def test_the_app_serves_no_canned_reasoning_feed(client: TestClient) -> None:
    """No route sends a feed that says a security check passed when no check ran (#4825)."""
    assert client.get("/v1/stream/events").status_code == 404
    schema_paths = client.get("/openapi.json").json()["paths"]
    assert not [path for path in schema_paths if path.startswith(("/v1/stream", "/v1/ws"))]
    route_paths = {getattr(route, "path", "") for route in create_app().routes}
    assert "/v1/ws/reasoning" not in route_paths


def test_serve_cli_help(runner: CliRunner) -> None:
    """Test devops serve --help CLI output."""
    result = runner.invoke(serve_app, ["--help"])
    assert result.exit_code == 0
    assert "FastAPI REST & OpenAPI Service Engine" in result.output
    assert "--host" in result.output
    assert "--port" in result.output
    assert "--reload" in result.output


def test_serve_cli_invocation_mocked(runner: CliRunner, server_starter: Any) -> None:
    """Test devops serve starts the server on the host and the port that it gets."""
    result = runner.invoke(serve_app, ["--host", "::1", "--port", "9000"])

    assert (result.exit_code, [(call.host, call.port) for call in server_starter.calls]) == (
        0,
        [("::1", 9000)],
    )


def test_serve_service_mode_flags_rejected(runner: CliRunner) -> None:
    """Test --service rejects --workers > 1 and --reload with exit code 2."""
    res_workers = runner.invoke(serve_app, ["--service", "--workers", "2"])
    res_reload = runner.invoke(serve_app, ["--service", "--reload"])

    assert (
        res_workers.exit_code,
        "--workers > 1" in res_workers.output,
        res_reload.exit_code,
        "--reload" in res_reload.output,
    ) == (2, True, 2, True)


def _generate_app_pem() -> str:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()


_TEST_APP_PEM = _generate_app_pem()


def _set_github_app(
    monkeypatch: pytest.MonkeyPatch,
    *,
    key: bool = True,
    github_api: GitHubApiFake | None = None,
) -> None:
    """The Service's GitHub App settings, and its private key in the environment unless `key` is
    False, as Secret devops/devops-cli gives it to the pod (ADR 0059)."""
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_GITHUB_APP_APP_ID", "1001")
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_GITHUB_APP_INSTALLATION_IDS", '{"example-org": 42}')
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_GITHUB_APP_SLUG", "devops-roadmap")
    if key:
        monkeypatch.setenv(CONST_GITHUB_APP_PRIVATE_KEY_ENV, _TEST_APP_PEM)
    else:
        monkeypatch.delenv(CONST_GITHUB_APP_PRIVATE_KEY_ENV, raising=False)
    if github_api is not None:
        github_api.route(
            "GET",
            "/app/installations/42",
            github_json({"permissions": required_installation_permissions()}),
        )


def test_serve_service_mode_config_validation(
    runner: CliRunner, monkeypatch: pytest.MonkeyPatch
) -> None:
    """--service needs repos, the GitHub App's settings and key, and valid JSON webhook secrets."""
    # 1. Missing repos
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_REPOS", "[]")
    res_repos = runner.invoke(serve_app, ["--service"])

    # 2. Missing GitHub App settings
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_REPOS", '["example-org/repo1"]')
    res_app = runner.invoke(serve_app, ["--service"])

    # 3. The App's settings, but no private key in the environment
    _set_github_app(monkeypatch, key=False)
    res_key = runner.invoke(serve_app, ["--service"])

    # 4. Missing webhook_secret
    _set_github_app(monkeypatch)
    monkeypatch.delenv("DEVOPS_CLI_SERVICE_GITHUB_APP_WEBHOOK_SECRET", raising=False)
    res_no_secret = runner.invoke(serve_app, ["--service"])

    assert (
        res_repos.exit_code,
        "service.repos" in res_repos.output,
        res_app.exit_code,
        "service.github_app.app_id, service.github_app.installation_ids, "
        "service.github_app.slug" in " ".join(res_app.output.split()),
        res_key.exit_code,
        CONST_GITHUB_APP_PRIVATE_KEY_ENV in " ".join(res_key.output.split()),
        "devops-roadmap[bot]" in " ".join(res_key.output.split()),
        res_no_secret.exit_code,
        "service.github_app.webhook_secret" in res_no_secret.output,
    ) == (1, True, 1, True, 1, True, True, 1, True)


def test_serve_service_mode_with_empty_installation_ids_exits_1_naming_the_overrides_file(
    runner: CliRunner, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An empty owner map stops the Service start with the setting and the cluster override (#8714)."""
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_REPOS", '["example-org/repo1"]')
    _set_github_app(monkeypatch)
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_GITHUB_APP_INSTALLATION_IDS", "{}")

    result = runner.invoke(serve_app, ["--service"])

    output = " ".join(result.output.split())
    assert (
        result.exit_code,
        "service.github_app.installation_ids" in output,
        "DEVOPS_CLI_CONFIG_OVERRIDE" in output,
        "devops-cli-config-overrides" in output,
    ) == (1, True, True, True)


def test_serve_service_mode_success(
    runner: CliRunner,
    monkeypatch: pytest.MonkeyPatch,
    server_starter: Any,
    github_api: GitHubApiFake,
) -> None:
    """Test valid --service invocation starts the server without banner."""
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_REPOS", '["example-org/repo1"]')
    _set_github_app(monkeypatch, github_api=github_api)
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_GITHUB_APP_WEBHOOK_SECRET", "secret-1")

    result = runner.invoke(serve_app, ["--service", "--host", "::1", "--port", "8787"])

    assert (
        result.exit_code,
        [(call.host, call.port, call.factory, call.log_config) for call in server_starter.calls],
    ) == (0, [("::1", 8787, True, service_log_config("info"))])


def test_serve_service_mode_gives_the_service_its_metrics_port(
    runner: CliRunner,
    monkeypatch: pytest.MonkeyPatch,
    server_starter: Any,
    github_api: GitHubApiFake,
) -> None:
    """`devops serve --service` gives the Service factory the metrics port and the host of the
    server, so the counters stay scrapeable after uvicorn closes its socket (#4876)."""
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_REPOS", '["example-org/repo1"]')
    _set_github_app(monkeypatch, github_api=github_api)
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_GITHUB_APP_WEBHOOK_SECRET", "secret-1")

    result = runner.invoke(serve_app, ["--service", "--host", "::1", "--port", "8787"])
    factory = server_starter.calls[0].target

    assert (
        result.exit_code,
        factory.keywords["metrics_host"],
        factory.keywords["metrics_port"],
    ) == (0, "::1", CONST_SERVICE_METRICS_PORT)


def test_serve_service_mode_leaves_logging_to_the_server(
    runner: CliRunner,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    server_starter: Any,
    github_api: GitHubApiFake,
) -> None:
    """`devops serve --service` hands its JSON logging to uvicorn, which applies it as it starts.

    The command configured the process's logging itself before it called uvicorn: it cleared the
    root logger's handlers and stopped the `devops_cli` loggers propagating. Run in process with
    uvicorn doubled, as here, it left that in place for every later test, so a test's caplog never
    saw a `devops_cli` record.
    """
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_REPOS", '["example-org/repo1"]')
    _set_github_app(monkeypatch, github_api=github_api)
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_GITHUB_APP_WEBHOOK_SECRET", "secret-1")

    result = runner.invoke(serve_app, ["--service"])
    logging.getLogger("devops_cli.server").warning("a record after the service command")

    assert (result.exit_code, "a record after the service command" in caplog.text) == (0, True)


def test_serve_service_mode_hands_the_starter_an_app_factory_and_the_json_log_config(
    runner: CliRunner,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    server_starter: Any,
    github_api: GitHubApiFake,
) -> None:
    """The command gives the starter a factory and the JSON `log_config`, and builds no app itself.

    uvicorn builds the service app from a factory after it applies the `log_config`, so the warning
    of an empty webhook secret is logged as JSON. The fake builds exactly one app, inside the start.
    """
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_REPOS", '["example-org/repo1", "example-org/repo2"]')
    _set_github_app(monkeypatch, github_api=github_api)
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_GITHUB_APP_WEBHOOK_SECRET", "secret-1")

    result = runner.invoke(serve_app, ["--service"])

    assert (
        result.exit_code,
        [(call.factory, call.log_config) for call in server_starter.calls],
        len(server_starter.apps),
    ) == (
        0,
        [(True, service_log_config("info"))],
        1,
    )


# =============================================================================
# Dry runs (#2260)
# =============================================================================


def _plan_lines(output: str) -> list[str]:
    """The numbered lines of a request plan, without their numbers."""
    import re

    return [line.split(". ", 1)[1] for line in output.splitlines() if re.match(r"^\s*\d+\. ", line)]


@pytest.mark.parametrize("flag_first", [True, False])
def test_serve_dry_run_lists_the_bind_and_the_start(cli: Any, flag_first: bool) -> None:
    """A dry run builds no app, starts no server, and lists the bind and the start."""
    from devops_cli.server.start import install_server_starter

    class NoServer:
        def start(self, target: Any, /, **options: Any) -> None:
            raise AssertionError("no server")

    install_server_starter(NoServer())
    argv = ["serve", "--host", "127.0.0.1", "--port", "9000", "--workers", "2"]
    with patch("devops_cli.server.app.create_app", side_effect=AssertionError("no app")):
        result = cli(["--dry-run", *argv] if flag_first else [*argv, "--dry-run"])

    assert result.exit_code == 0, result.output
    assert _plan_lines(result.output) == [
        "BIND tcp 127.0.0.1:9000",
        "START uvicorn rest app (host=127.0.0.1 port=9000 workers=2 log_level=info)",
    ]


def test_serve_service_dry_run_reads_no_settings(cli: Any) -> None:
    """`serve --service --dry-run` loads no settings and reads no credential."""
    from devops_cli.server.start import install_server_starter

    class NoServer:
        def start(self, target: Any, /, **options: Any) -> None:
            raise AssertionError("no server")

    install_server_starter(NoServer())
    with (
        patch(
            "devops_cli.config.settings.load_settings", side_effect=AssertionError("no settings")
        ),
        patch("keyring.get_password", side_effect=AssertionError("no credential")),
    ):
        result = cli(["serve", "--service", "--port", "9000", "--dry-run"])

    assert result.exit_code == 0, result.output
    assert _plan_lines(result.output) == [
        "BIND tcp 127.0.0.1:9000",
        f"BIND tcp 127.0.0.1:{CONST_SERVICE_METRICS_PORT}",
        "START uvicorn service app (host=127.0.0.1 port=9000)",
    ]


def test_serve_starts_what_its_plan_lists(cli: Any, server_starter: Any) -> None:
    """The start passes the server the options of the plan."""
    argv = ["serve", "--host", "::1", "--port", "9000", "--workers", "2"]
    planned = _plan_lines(cli([*argv, "--dry-run"]).output)
    result = cli(argv)

    assert result.exit_code == 0, result.output
    options = " ".join(f"{name}={value}" for name, value in server_starter.calls[0].options.items())
    assert planned == ["BIND tcp ::1:9000", f"START uvicorn rest app ({options})"]
