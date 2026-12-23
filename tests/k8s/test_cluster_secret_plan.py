"""The cluster Secret table, source resolution, and push planning.

Offline: a stub keyring backend and a fake cluster standing in for process execution,
so the tests verify planning, dry-run requests, derived entries, and table invariants
without touching a real cluster.
"""

from __future__ import annotations

import json
import string
from typing import Any

import pytest
import typer
from click.testing import CliRunner

from devops_cli.commands.k8s.cluster_secret_push import push_secrets, run_push
from devops_cli.config.constants import CONST_K8S_MATTERMOST_URL
from devops_cli.config.env import (
    keyring_names,
    option_env_vars,
    secret_keys,
)
from devops_cli.config.settings import ArgoCDConfig, reset_settings_cache
from devops_cli.k8s.cluster_secrets import (
    CLUSTER_SECRETS,
    DEVOPS_CACHE_VALKEY_AGENT_KEY,
    DEVOPS_CACHE_VALKEY_AUTH_KEY,
    DEVOPS_CACHE_VALKEY_BRAIN_KEY,
    DEVOPS_CACHE_VALKEY_METRICS_KEY,
    DEVOPS_CACHE_VALKEY_SWEEP_KEY,
    LLM_GATEWAY_MASTER_KEY,
    ClusterSecret,
    DerivedSource,
    KeyringSource,
    LiteralSource,
    SecretEntry,
    SecretGenerator,
    SettingSource,
    keyring_only_keys,
    load_cluster_secrets_table,
    secrets_by_ref,
)
from devops_cli.k8s.secret_push import (
    EntryState,
    PushMode,
    PushOptions,
    PushResult,
    dry_run_push,
    plan_push,
    secret_line,
)
from tests.support.cluster_secret_fakes import (
    APP_KEY,
    APP_KEY_ENTRY,
    FakeCluster,
)
from tests.support.fakes.keyring import FakeKeyring
from tests.support.fakes.process import ProcessAnswer, ProcessFake
from tests.support.paths import FIXTURES

# The Secret table and the push command read the environment tree.
pytestmark = pytest.mark.usefixtures("environment_repo")

_push_app = typer.Typer()
_push_app.command()(push_secrets)
PUSH_COMMAND = typer.main.get_command(_push_app)

GATEWAY_KEY = "sk-keyring-gateway-value-0001"
QDRANT_KEY = "qdrant-keyring-value-0001"
QDRANT_READ_ONLY_KEY = "qdrant-read-only-keyring-value-0001"
CACHE_PASSWORD = "cache-keyring-value-0001"
DEVOPS_CACHE_PASSWORD = "devops-cache-keyring-value-0001"
TUNNEL_TOKEN = "tunnel-keyring-value-0001"
SEARXNG_METRICS_PASSWORD = "searxng-metrics-keyring-value-0001"
FULL_KEYRING = {
    LLM_GATEWAY_MASTER_KEY: GATEWAY_KEY,
    "qdrant_api_key": QDRANT_KEY,
    "qdrant_read_only_api_key": QDRANT_READ_ONLY_KEY,
    "valkey_password": CACHE_PASSWORD,
    DEVOPS_CACHE_VALKEY_AUTH_KEY: DEVOPS_CACHE_PASSWORD,
    DEVOPS_CACHE_VALKEY_SWEEP_KEY: "devops-cache-sweep-value-0001",
    DEVOPS_CACHE_VALKEY_BRAIN_KEY: "devops-cache-brain-value-0001",
    DEVOPS_CACHE_VALKEY_AGENT_KEY: "devops-cache-agent-value-0001",
    DEVOPS_CACHE_VALKEY_METRICS_KEY: "devops-cache-metrics-value-0001",
    "cloudflare_tunnel_token": TUNNEL_TOKEN,
    "service_github_app_private_key": APP_KEY,
    "searxng_metrics_password": SEARXNG_METRICS_PASSWORD,
}
NOTIFIER = "argocd/argocd-notifications-secret"
NOTIFIER_KEYRING = "argocd_github_app_private_key"
NOTIFIER_PEM = "-----BEGIN TEST KEY-----\nnotifier-key-body-0001\n-----END TEST KEY-----\n"
NOTIFIER_APP_ID = "123456"
NOTIFIER_INSTALLATION_ID = "7890123"

INFRA_SSH_KEY = "devops/infra-ssh-key"
INFRA_SSH_KEYRING = "infra_ssh_private_key"
INFRA_SSH_PEM = "-----BEGIN TEST KEY-----\ninfra-ssh-key-body-0001\n-----END TEST KEY-----\n"

DB_KEY = "example_db_password"
DB_USER = "app/user"
DSN_TEMPLATE = "postgres://{user}:{password}@db.example.com:5432/app?sslmode=require"


@pytest.fixture
def cluster(process_fake: ProcessFake, monkeypatch: pytest.MonkeyPatch) -> FakeCluster:
    monkeypatch.setenv("DEVOPS_CLI_TELEMETRY_ENABLED", "false")
    monkeypatch.setenv("K8S_CONTEXT", "test-ctx")
    monkeypatch.setenv("K8S_NAMESPACE", "test")
    fake = FakeCluster()
    process_fake.answer(lambda _call: True, ProcessAnswer(side_effect=fake))
    return fake


def _install(
    monkeypatch: pytest.MonkeyPatch,
    cluster: FakeCluster,
    keyring_store: FakeKeyring,
    **values: Any,
) -> FakeKeyring:
    keyring_store.values.clear()
    keyring_store.values.update(values.get("values", FULL_KEYRING))
    keyring_store.locked = values.get("locked", False)
    keyring_store.events = cluster.events
    monkeypatch.delenv("DEVOPS_CLI_HEADLESS_AUTH", raising=False)
    return keyring_store


@pytest.fixture
def stub_keyring(
    monkeypatch: pytest.MonkeyPatch, cluster: FakeCluster, keyring_store: FakeKeyring
) -> FakeKeyring:
    return _install(monkeypatch, cluster, keyring_store)


def _push(*args: str) -> Any:
    runner = CliRunner()
    return runner.invoke(PUSH_COMMAND, ["--context", "test-ctx", *args])


def _notifier_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DEVOPS_CLI_ARGOCD_GITHUB_APP_ID", NOTIFIER_APP_ID)
    monkeypatch.setenv("DEVOPS_CLI_ARGOCD_GITHUB_APP_INSTALLATION_ID", NOTIFIER_INSTALLATION_ID)
    reset_settings_cache()


def _context_free(argv: tuple[str, ...] | list[str]) -> list[str]:
    """The argv without `--context NAME`, as the fake cluster records it."""
    args = list(argv)
    if "--context" in args:
        index = args.index("--context")
        del args[index : index + 2]
    return args


def _db_row(*, dsn_first: bool = False) -> Any:
    """A basic-auth database Secret whose `DSN` is derived from its user and its password."""
    password_source = KeyringSource(DB_KEY)
    dsn = SecretEntry(
        "DSN",
        DerivedSource(DSN_TEMPLATE, {"user": LiteralSource(DB_USER), "password": password_source}),
    )
    username = SecretEntry("username", LiteralSource(DB_USER))
    password = SecretEntry("password", password_source, generator=SecretGenerator("urlsafe", 32))
    entries = (dsn, username, password) if dsn_first else (username, password, dsn)
    return ClusterSecret(
        "devops", "example-db", "devops", entries, secret_type="kubernetes.io/basic-auth"
    )


def _hook_row(hook: KeyringSource, *, required: bool = True) -> Any:
    """A Secret whose `url` is derived from a hook ID in the keyring."""
    from devops_cli.config.constants import CONST_K8S_MATTERMOST_URL

    url = DerivedSource(f"{CONST_K8S_MATTERMOST_URL}/hooks/{{hook}}", {"hook": hook})
    return ClusterSecret(
        "devops", "example-hook", "devops", (SecretEntry("url", url, required=required),)
    )


def test_table_holds_each_secret_entry_with_its_source_and_restarts() -> None:
    table = load_cluster_secrets_table()
    rows = [
        (
            secret.ref,
            entry.key,
            secret.stack,
            entry.required,
            entry.generator,
            str(entry.adopt_from) if entry.adopt_from else None,
            tuple(str(w) for w in secret.restarts),
        )
        for secret in table
        for entry in secret.entries
    ]
    assert rows == [
        (
            "llm/llm-gateway-secrets",
            "master-key",
            "llm",
            True,
            SecretGenerator(encoding="hex", nbytes=24, prefix="sk-"),
            None,
            ("deployment/llm-gateway",),
        ),
        (
            "llm/llm-gateway-secrets",
            "gemini-api-key",
            "llm",
            False,
            None,
            None,
            ("deployment/llm-gateway",),
        ),
        (
            "llm/llm-gateway-secrets",
            "anthropic-api-key",
            "llm",
            False,
            None,
            None,
            ("deployment/llm-gateway",),
        ),
        (
            "llm/llm-gateway-secrets",
            "openrouter-api-key",
            "llm",
            False,
            None,
            None,
            ("deployment/llm-gateway",),
        ),
        (
            "llm/qdrant-api-key",
            "api-key",
            "llm",
            True,
            SecretGenerator(encoding="urlsafe", nbytes=32, prefix=""),
            None,
            ("statefulset/qdrant", "statefulset/open-webui"),
        ),
        (
            "llm/qdrant-api-key",
            "read-only-api-key",
            "llm",
            True,
            SecretGenerator(encoding="urlsafe", nbytes=32, prefix=""),
            None,
            ("statefulset/qdrant", "statefulset/open-webui"),
        ),
        (
            "llm/valkey-auth",
            "VALKEY_PASSWORD",
            "llm",
            True,
            SecretGenerator(encoding="hex", nbytes=32, prefix=""),
            None,
            ("deployment/valkey", "statefulset/open-webui"),
        ),
        (
            "cloudflared/cloudflared-token",
            "token",
            "base",
            False,
            None,
            None,
            ("deployment/cloudflared",),
        ),
        (
            "monitoring/grafana-admin",
            "admin-user",
            "infra",
            True,
            None,
            None,
            ("deployment/grafana",),
        ),
        (
            "monitoring/grafana-admin",
            "admin-password",
            "infra",
            True,
            SecretGenerator(encoding="urlsafe", nbytes=32, prefix=""),
            "monitoring/grafana admin-password",
            ("deployment/grafana",),
        ),
        (
            "monitoring/grafana-admin",
            "secret-key",
            "infra",
            True,
            SecretGenerator(encoding="urlsafe", nbytes=32, prefix=""),
            None,
            ("deployment/grafana",),
        ),
        (
            "monitoring/grafana-admin",
            "llm-gateway-key",
            "infra",
            True,
            SecretGenerator(encoding="hex", nbytes=24, prefix="sk-"),
            None,
            ("deployment/grafana",),
        ),
        (
            "monitoring/grafana-image-renderer",
            "token",
            "infra",
            True,
            SecretGenerator(encoding="urlsafe", nbytes=32, prefix=""),
            None,
            ("deployment/grafana", "deployment/grafana-image-renderer"),
        ),
        ("monitoring/alertmanager-mattermost", "url", "infra", False, None, None, ()),
        ("argocd/argocd-notifications-secret", "github-appID", "infra", True, None, None, ()),
        (
            "argocd/argocd-notifications-secret",
            "github-installationID",
            "infra",
            True,
            None,
            None,
            (),
        ),
        ("argocd/argocd-notifications-secret", "github-privateKey", "infra", True, None, None, ()),
        (
            "argocd/argocd-notifications-secret",
            "mattermost-deploys-url",
            "infra",
            False,
            None,
            None,
            (),
        ),
        ("gitea/gitea-admin", "username", "gitea", True, None, None, ("deployment/gitea",)),
        ("gitea/gitea-admin", "password", "gitea", True, None, None, ("deployment/gitea",)),
        ("argocd/gitea-repo-creds", "url", "gitea", True, None, None, ()),
        ("argocd/gitea-repo-creds", "username", "gitea", True, None, None, ()),
        ("argocd/gitea-repo-creds", "type", "gitea", True, None, None, ()),
        ("argocd/gitea-repo-creds", "password", "gitea", True, None, None, ()),
        ("mattermost/mattermost-db", "username", "chat", True, None, None, ()),
        (
            "mattermost/mattermost-db",
            "password",
            "chat",
            True,
            SecretGenerator(encoding="urlsafe", nbytes=32, prefix=""),
            "mattermost/mattermost-db password",
            (),
        ),
        ("mattermost/mattermost-db", "DB_CONNECTION_STRING", "chat", True, None, None, ()),
        (
            "object-store/seaweedfs-admin",
            "adminUser",
            "infra",
            True,
            None,
            None,
            ("statefulset/seaweedfs-admin",),
        ),
        (
            "object-store/seaweedfs-admin",
            "adminPassword",
            "infra",
            True,
            SecretGenerator(encoding="urlsafe", nbytes=32, prefix=""),
            None,
            ("statefulset/seaweedfs-admin",),
        ),
        (
            "object-store/seaweedfs-s3",
            "s3.json",
            "infra",
            True,
            None,
            None,
            ("deployment/seaweedfs-s3",),
        ),
        (
            "research/searxng",
            "SEARXNG_SECRET",
            "research",
            True,
            SecretGenerator(encoding="hex", nbytes=32, prefix=""),
            None,
            ("deployment/searxng",),
        ),
        (
            "research/searxng-metrics-auth",
            "username",
            "research",
            True,
            None,
            None,
            ("deployment/searxng",),
        ),
        (
            "research/searxng-metrics-auth",
            "password",
            "research",
            False,
            None,
            None,
            ("deployment/searxng",),
        ),
        (
            "llm/valkey-devops-auth",
            "password",
            "llm",
            True,
            SecretGenerator(encoding="hex", nbytes=32, prefix=""),
            None,
            ("deployment/valkey-devops",),
        ),
        (
            "llm/valkey-devops-auth",
            "sweep",
            "llm",
            True,
            SecretGenerator(encoding="hex", nbytes=32, prefix=""),
            None,
            ("deployment/valkey-devops",),
        ),
        (
            "llm/valkey-devops-auth",
            "brain",
            "llm",
            True,
            SecretGenerator(encoding="hex", nbytes=32, prefix=""),
            None,
            ("deployment/valkey-devops",),
        ),
        (
            "llm/valkey-devops-auth",
            "agent",
            "llm",
            True,
            SecretGenerator(encoding="hex", nbytes=32, prefix=""),
            None,
            ("deployment/valkey-devops",),
        ),
        (
            "llm/valkey-devops-auth",
            "metrics",
            "llm",
            True,
            SecretGenerator(encoding="hex", nbytes=32, prefix=""),
            None,
            ("deployment/valkey-devops",),
        ),
        (
            "llm/valkey-devops-auth",
            "users.acl",
            "llm",
            True,
            None,
            None,
            ("deployment/valkey-devops",),
        ),
        (
            "devops/valkey-roadmap-auth",
            "brain",
            "devops",
            True,
            SecretGenerator(encoding="hex", nbytes=32, prefix=""),
            None,
            ("deployment/valkey-roadmap", "deployment/roadmap-service"),
        ),
        (
            "devops/valkey-roadmap-auth",
            "brainmcp",
            "devops",
            True,
            SecretGenerator(encoding="urlsafe", nbytes=32, prefix=""),
            None,
            ("deployment/valkey-roadmap", "deployment/roadmap-service"),
        ),
        (
            "devops/valkey-roadmap-auth",
            "agent",
            "devops",
            True,
            SecretGenerator(encoding="hex", nbytes=32, prefix=""),
            None,
            ("deployment/valkey-roadmap", "deployment/roadmap-service"),
        ),
        (
            "devops/valkey-roadmap-auth",
            "metrics",
            "devops",
            True,
            SecretGenerator(encoding="hex", nbytes=32, prefix=""),
            None,
            ("deployment/valkey-roadmap", "deployment/roadmap-service"),
        ),
        (
            "devops/valkey-roadmap-auth",
            "router",
            "devops",
            True,
            SecretGenerator(encoding="urlsafe", nbytes=32, prefix=""),
            None,
            ("deployment/valkey-roadmap", "deployment/roadmap-service"),
        ),
        (
            "devops/valkey-roadmap-auth",
            "sweep",
            "devops",
            True,
            SecretGenerator(encoding="urlsafe", nbytes=32, prefix=""),
            None,
            ("deployment/valkey-roadmap", "deployment/roadmap-service"),
        ),
        (
            "devops/valkey-roadmap-auth",
            "users.acl",
            "devops",
            True,
            None,
            None,
            ("deployment/valkey-roadmap", "deployment/roadmap-service"),
        ),
        (
            "devops/mcp-server",
            "DEVOPS_CLI_MCP_TOKEN",
            "devops",
            True,
            SecretGenerator(encoding="urlsafe", nbytes=32, prefix=""),
            None,
            ("deployment/mcp-server",),
        ),
        (
            "devops/mcp-server",
            "DEVOPS_CLI_ARGOCD_TOKEN",
            "devops",
            False,
            None,
            None,
            ("deployment/mcp-server",),
        ),
        (
            "devops/mcp-server",
            "DEVOPS_CLI_GRAFANA_TOKEN",
            "devops",
            False,
            None,
            None,
            ("deployment/mcp-server",),
        ),
        (
            "devops/brain-mcp",
            "DEVOPS_CLI_ROADMAP_BRAIN_TOKEN",
            "devops",
            True,
            SecretGenerator(encoding="urlsafe", nbytes=32, prefix=""),
            None,
            ("deployment/brain-mcp",),
        ),
        (
            "devops/brain-mcp",
            "DEVOPS_CLI_ROADMAP_STATE_PASSWORD",
            "devops",
            True,
            None,
            None,
            ("deployment/brain-mcp",),
        ),
        (
            "devops/brain-mcp",
            "DEVOPS_CLI_QDRANT_API_KEY",
            "devops",
            True,
            None,
            None,
            ("deployment/brain-mcp",),
        ),
        (
            "devops/brain-mcp",
            "DEVOPS_CLI_AI_API_KEY",
            "devops",
            False,
            None,
            None,
            ("deployment/brain-mcp",),
        ),
        ("devops/infra-ssh-key", "id_ed25519", "devops", False, None, None, ()),
        ("devops/renovate", "DEVOPS_CLI_RENOVATE_GITHUB_APP_ID", "devops", False, None, None, ()),
        (
            "devops/renovate",
            "DEVOPS_CLI_RENOVATE_GITHUB_APP_INSTALLATION_ID",
            "devops",
            False,
            None,
            None,
            (),
        ),
        (
            "devops/renovate",
            "DEVOPS_CLI_RENOVATE_GITHUB_APP_PRIVATE_KEY",
            "devops",
            False,
            None,
            None,
            (),
        ),
        (
            "devops/devops-cli",
            "DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY",
            "devops",
            True,
            None,
            None,
            ("deployment/roadmap-service",),
        ),
        (
            "devops/devops-cli",
            "DEVOPS_CLI_SERVICE_GITHUB_APP_WEBHOOK_SECRET",
            "devops",
            False,
            None,
            None,
            ("deployment/roadmap-service",),
        ),
        (
            "devops/devops-cli",
            "DEVOPS_CLI_FIRECRAWL_API_KEY",
            "devops",
            False,
            None,
            None,
            ("deployment/roadmap-service",),
        ),
        (
            "devops/devops-cli",
            "DEVOPS_CLI_VALKEY_PASSWORD",
            "devops",
            True,
            SecretGenerator(encoding="hex", nbytes=32, prefix=""),
            "llm/valkey-devops-auth password",
            ("deployment/roadmap-service",),
        ),
        (
            "devops/devops-cli",
            "VALKEY_SWEEP_PASSWORD",
            "devops",
            True,
            SecretGenerator(encoding="hex", nbytes=32, prefix=""),
            "llm/valkey-devops-auth sweep",
            ("deployment/roadmap-service",),
        ),
        (
            "devops/devops-cli",
            "VALKEY_BRAIN_PASSWORD",
            "devops",
            True,
            SecretGenerator(encoding="hex", nbytes=32, prefix=""),
            "llm/valkey-devops-auth brain",
            ("deployment/roadmap-service",),
        ),
        (
            "devops/devops-cli",
            "VALKEY_AGENT_PASSWORD",
            "devops",
            True,
            SecretGenerator(encoding="hex", nbytes=32, prefix=""),
            "llm/valkey-devops-auth agent",
            ("deployment/roadmap-service",),
        ),
        (
            "devops/devops-cli",
            "DEVOPS_CLI_MCP_STAGE_TOKEN",
            "devops",
            False,
            None,
            "devops/mcp-server DEVOPS_CLI_MCP_TOKEN",
            ("deployment/roadmap-service",),
        ),
        (
            "devops/devops-cli",
            "DEVOPS_CLI_MCP_IMPLEMENT_TOKEN",
            "devops",
            False,
            None,
            "devops/mcp-server DEVOPS_CLI_MCP_TOKEN",
            ("deployment/roadmap-service",),
        ),
        (
            "devops/devops-cli",
            "DEVOPS_CLI_QDRANT_API_KEY",
            "devops",
            True,
            SecretGenerator(encoding="urlsafe", nbytes=32, prefix=""),
            "llm/qdrant-api-key read-only-api-key",
            ("deployment/roadmap-service",),
        ),
        (
            "devops/devops-cli",
            "ROADMAP_API_TOKEN_GRAFANA",
            "devops",
            True,
            SecretGenerator(encoding="urlsafe", nbytes=32, prefix=""),
            None,
            ("deployment/roadmap-service",),
        ),
        (
            "devops/devops-cli",
            "ROADMAP_API_TOKEN_STARTPAGE",
            "devops",
            True,
            SecretGenerator(encoding="urlsafe", nbytes=32, prefix=""),
            None,
            ("deployment/roadmap-service",),
        ),
        (
            "devops/devops-cli",
            "ROADMAP_API_TOKEN_CLI",
            "devops",
            True,
            SecretGenerator(encoding="urlsafe", nbytes=32, prefix=""),
            None,
            ("deployment/roadmap-service",),
        ),
        (
            "devops/devops-cli",
            "DEVOPS_CLI_SERVICE_API_TOKENS",
            "devops",
            True,
            None,
            None,
            ("deployment/roadmap-service",),
        ),
        (
            "devops/qdrant-api-key",
            "api-key",
            "devops",
            True,
            SecretGenerator(encoding="urlsafe", nbytes=32, prefix=""),
            "llm/qdrant-api-key api-key",
            (),
        ),
        (
            "devops/qdrant-research-token",
            "api-key",
            "devops",
            True,
            None,
            None,
            ("deployment/roadmap-service",),
        ),
        (
            "devops/openrouter-activity",
            "DEVOPS_CLI_OPENROUTER_MANAGEMENT_KEY",
            "devops",
            False,
            None,
            None,
            (),
        ),
        (
            "devops/branch-gate-gitea",
            "token",
            "devops",
            False,
            None,
            None,
            (),
        ),
    ]


def test_valkey_role_passwords_and_derived_aclfile(
    cluster: FakeCluster, monkeypatch: pytest.MonkeyPatch, keyring_store: FakeKeyring
) -> None:
    """The plan generates one hex password for each role user of the cache Valkey, disables the
    default user, grants `sweep` all five cache prefixes, restricts role users from ACL, gives
    `metrics` the nine scrape commands, and adopts role passwords into `devops/devops-cli`
    (#4704, #6600)."""
    backend = _install(monkeypatch, cluster, keyring_store, values={})
    (row,) = [s for s in load_cluster_secrets_table() if s.ref == "llm/valkey-devops-auth"]
    plan = plan_push([row], PushOptions(context="test-ctx"))
    values = {entry.entry.key: entry.value or "" for entry in plan.secrets[0].entries}
    roles = ("sweep", "brain", "agent", "metrics")
    acl = values.get("users.acl", "")
    users = {line.split()[1]: line for line in acl.splitlines() if line.startswith("user ")}
    default_line = users.get("default", "")
    assert (
        [key for key in roles if len(values.get(key, "")) != 64],
        [key for key in roles if not set(values.get(key, "")) <= set("0123456789abcdef")],
        list(users),
        default_line.startswith(f"user default off >{values.get('password', '')}"),
        "user default on" in acl,
        "~" in default_line or "+" in default_line,
        [f"user {key} on >{values.get(key, '')} " in acl for key in roles],
    ) == ([], [], ["default", "sweep", "brain", "agent", "metrics"], True, False, False, [True] * 4)

    assert (
        [
            pattern in users.get("sweep", "")
            for pattern in (
                "~valkey:roadmap:*",
                "~valkey:gh:*",
                "~valkey:rag:*",
                "~valkey:brain:*",
                "~valkey:threat_intel:*",
            )
        ],
        "~valkey:brain:*" in users.get("brain", ""),
        "%R~valkey:roadmap:*" in users.get("brain", ""),
        "~valkey:rag:*" in users.get("agent", ""),
        "%R~valkey:brain:v1:fact:*" in users.get("agent", ""),
        "~valkey:roadmap:*" in users.get("agent", ""),
        [
            token in users.get("metrics", "")
            for token in (
                "+info",
                "+config|get",
                "+latency|latest",
                "+latency|histogram",
                "+slowlog|len",
                "+slowlog|get",
                "+commandlog|len",
                "+command|info",
                "+client|setname",
            )
        ],
        [
            token in users.get("metrics", "")
            for token in (
                "+dbsize",
                "+client|list",
                "+memory|usage",
                "+ping",
                "+@all",
                "+@write",
                "~",
            )
        ],
        [
            token in users.get(key, "")
            for key in ("sweep", "brain", "agent")
            for token in ("+@all", "-@dangerous")
        ],
        [
            token in users.get(key, "")
            for key in ("sweep", "brain", "agent", "metrics")
            for token in ("+acl", "+acl|list")
        ],
    ) == (
        [True] * 5,
        True,
        True,
        True,
        True,
        False,
        [True] * 9,
        [False] * 7,
        [True] * 6,
        [False] * 8,
    )

    backend.values.update(
        {
            entry.entry.source.key: entry.value or ""
            for entry in plan.secrets[0].entries
            if isinstance(entry.entry.source, KeyringSource)
        }
    )
    cluster.add_secret("llm", "valkey-devops-auth", values)
    again = plan_push([row], PushOptions(context="test-ctx"))
    assert (
        [(entry.entry.key, entry.state) for entry in again.secrets[0].entries],
        again.secrets[0].data().get("users.acl"),
    ) == ([(key, EntryState.UNCHANGED) for key in values], values["users.acl"])

    (devops_row,) = [s for s in load_cluster_secrets_table() if s.ref == "devops/devops-cli"]
    adopted = {
        entry.key: str(entry.adopt_from) if entry.adopt_from else None
        for entry in devops_row.entries
    }
    assert {
        k: adopted.get(k)
        for k in ("VALKEY_SWEEP_PASSWORD", "VALKEY_BRAIN_PASSWORD", "VALKEY_AGENT_PASSWORD")
    } == {
        "VALKEY_SWEEP_PASSWORD": "llm/valkey-devops-auth sweep",
        "VALKEY_BRAIN_PASSWORD": "llm/valkey-devops-auth brain",
        "VALKEY_AGENT_PASSWORD": "llm/valkey-devops-auth agent",
    }


def test_valkey_roadmap_user_passwords_and_derived_aclfile(
    cluster: FakeCluster, monkeypatch: pytest.MonkeyPatch, keyring_store: FakeKeyring
) -> None:
    """The plan generates one password for each user of `valkey-roadmap` and builds the aclfile
    of Secret devops/valkey-roadmap-auth from them. The aclfile turns the user `default` off:
    `brain` reads and writes the brain keys and reads the maintenance pause, `agent` only reads
    the brain keys and the maintenance pause, and `metrics` holds the commands of an exporter
    scrape and no key (#7294, #8979). `router`, the user of the Service pod,
    reads and writes the brain keys, the coordination keys, the delivery marks and the pause of
    the Service. `sweep`, the user of a Job, reads and writes the request windows, the hold and
    the halt, and reads the brain keys and the sentinel (#4563). A second plan changes nothing."""
    backend = _install(monkeypatch, cluster, keyring_store, values={})
    (row,) = [s for s in load_cluster_secrets_table() if s.ref == "devops/valkey-roadmap-auth"]
    plan = plan_push([row], PushOptions(context="test-ctx"))
    values = {entry.entry.key: entry.value or "" for entry in plan.secrets[0].entries}
    users = ("brain", "brainmcp", "agent", "metrics", "router", "sweep")
    passwords = [values.get(key, "") for key in users]
    hex_digits = set("0123456789abcdef")
    urlsafe = set(string.ascii_letters + string.digits + "-_")
    old_kinds = ("item", "tool", "ref", "sync", "events", "proposal", "insight", "judged", "run")
    read_old = " ".join(f"%R~roadmap:v1:brain-{kind}*" for kind in old_kinds)
    write_old = " ".join(f"~roadmap:v1:brain-{kind}*" for kind in old_kinds)
    lines = values.get("users.acl", "").splitlines()
    assert (
        list(values),
        [len(password) for password in passwords],
        [
            password
            for password in (passwords[0], passwords[2], passwords[3])
            if not set(password) <= hex_digits
        ],
        [
            password
            for password in (passwords[1], passwords[4], passwords[5])
            if not set(password) <= urlsafe
        ],
        len(set(passwords)),
        len(lines),
        [line.split()[1] for line in lines],
        lines[1],
        lines[3],
        lines[4],
        lines[6],
    ) == (
        [*users, "users.acl"],
        [64, 43, 64, 64, 43, 43],
        [],
        [],
        6,
        7,
        ["default", "brain", "brainmcp", "agent", "metrics", "router", "sweep"],
        f"user brain on >{values.get('brain')} ~roadmap:v1:brain-* %R~roadmap:pause "
        "+@all -@dangerous +info +bgsave +bgrewriteaof",
        f"user agent on >{values.get('agent')} {read_old.replace('brain-run*', 'brain-run*')} "
        "%R~roadmap:pause +@read +@connection -@dangerous",
        f"user metrics on >{values.get('metrics')} +info +config|get +latency|latest "
        "+latency|histogram +slowlog|len +slowlog|get +commandlog|len +command|info "
        "+client|setname",
        f"user sweep on >{values.get('sweep')} ~roadmap:v1:limits:* ~roadmap:v1:hold:* "
        "~roadmap:v1:halt:* ~roadmap:v1:sched:* ~roadmap:v1:intake:* ~roadmap:v1:release:* "
        "~roadmap:v1:failures:* ~roadmap:v1:lock:record:* ~roadmap:v1:lock:sweep:* "
        "~roadmap:v1:absent:* "
        "~roadmap:v1:item:* ~roadmap:v1:items:* ~roadmap:v1:run:* ~roadmap:v1:runs:* "
        f"%R~roadmap:v1:sentinel {read_old} "
        "%R~roadmap:v1:brain-jobdigest* %R~roadmap:v1:brain-deny* "
        "~roadmap:v1:brain-pending-job* ~roadmap:v1:brain-limits:job:* %R~roadmap:pause "
        "+@all -@dangerous +info +rename",
    )
    brainmcp_line = lines[2]
    router_line = lines[5]
    assert all(
        token in brainmcp_line.split()
        for token in (
            "%R~roadmap:v1:brain-entries*",
            "~roadmap:v1:brain-pending-ws*",
            "~roadmap:v1:brain-limits:ws:*",
            "+@scripting",
            "-@dangerous",
        )
    )
    assert write_old in router_line
    assert "~roadmap:v1:brain-*" not in router_line.split()
    assert "~roadmap:v1:brain-*" not in lines[6].split()

    backend.values.update(
        {
            entry.entry.source.key: entry.value or ""
            for entry in plan.secrets[0].entries
            if isinstance(entry.entry.source, KeyringSource)
        }
    )
    cluster.add_secret("devops", "valkey-roadmap-auth", values)
    again = plan_push([row], PushOptions(context="test-ctx"))
    assert (
        [(entry.entry.key, entry.state) for entry in again.secrets[0].entries],
        again.secrets[0].data().get("users.acl"),
    ) == ([(key, EntryState.UNCHANGED) for key in values], values["users.acl"])


def test_the_object_store_admin_password_is_generated_and_the_s3_identities_file_is_empty() -> None:
    """The push makes the admin password under a keyring-only key, so the admin UI asks for a
    login, and it writes an identities file with no identity, so the S3 gateway refuses each
    request until a person adds an identity in the admin UI (#4750). The JWT keys have no row:
    the operator mints them."""
    rows = {secret.ref: secret for secret in load_cluster_secrets_table()}
    admin, s3 = rows["object-store/seaweedfs-admin"], rows["object-store/seaweedfs-s3"]
    (identities,) = s3.entries
    assert isinstance(identities.source, LiteralSource)

    assert (
        [(entry.key, entry.source, entry.generator) for entry in admin.entries],
        identities.key,
        json.loads(identities.source.value),
        "seaweedfs_admin_password" in keyring_only_keys(),
        sorted(ref for ref in rows if ref.startswith("object-store/")),
    ) == (
        [
            ("adminUser", LiteralSource("admin"), None),
            (
                "adminPassword",
                KeyringSource("seaweedfs_admin_password"),
                SecretGenerator("urlsafe", 32),
            ),
        ],
        "s3.json",
        {"identities": []},
        True,
        ["object-store/seaweedfs-admin", "object-store/seaweedfs-s3"],
    )


def test_generators_make_the_documented_shapes() -> None:
    table = load_cluster_secrets_table()
    gateway = next(s for s in table if s.ref == "llm/llm-gateway-secrets").entries[0].generator
    qdrant = next(s for s in table if s.ref == "llm/qdrant-api-key").entries[0].generator
    valkey = next(s for s in table if s.ref == "llm/valkey-auth").entries[0].generator
    assert gateway is not None
    assert qdrant is not None
    assert valkey is not None
    master, api_key, password = gateway.generate(), qdrant.generate(), valkey.generate()
    assert (master[:3], len(master), len(api_key) >= 43, len(password), int(password, 16) >= 0) == (
        "sk-",
        51,
        True,
        64,
        True,
    )


def test_tunnel_token_is_a_managed_credential() -> None:
    from devops_cli.config.env import get_all_env_var_specs
    from devops_cli.security.secrets import build_secret_registry

    specs = {spec.option_key for spec in get_all_env_var_specs() if spec.is_secret}
    registry = build_secret_registry()
    assert (
        "cloudflare.tunnel_token" in secret_keys(),
        keyring_names()["cloudflare.tunnel_token"],
        "cloudflare.tunnel_token" in specs,
        registry["cloudflare.tunnel_token"].env_vars,
    ) == (True, "cloudflare_tunnel_token", True, ("DEVOPS_CLI_CLOUDFLARE_TUNNEL_TOKEN",))


def test_the_gitea_admin_password_is_a_typed_managed_credential_and_its_user_a_literal() -> None:
    from devops_cli.config.env import get_all_env_var_specs
    from devops_cli.security.secrets import build_secret_registry

    gitea = next(s for s in load_cluster_secrets_table() if s.ref == "gitea/gitea-admin")
    username, password = gitea.entries
    specs = {spec.option_key for spec in get_all_env_var_specs() if spec.is_secret}
    registry = build_secret_registry()
    assert (
        (username.key, username.source),
        (password.key, password.source, password.required, password.generator),
        "gitea.admin_password" in secret_keys(),
        option_env_vars()["gitea.admin_password"],
        "gitea.admin_password" in specs,
        registry["gitea.admin_password"].env_vars,
    ) == (
        ("username", LiteralSource("gitea_admin")),
        ("password", KeyringSource("gitea_admin_password", "gitea.admin_password"), True, None),
        True,
        "DEVOPS_CLI_GITEA_ADMIN_PASSWORD",
        True,
        ("DEVOPS_CLI_GITEA_ADMIN_PASSWORD",),
    )


def test_the_command_and_the_push_read_one_row() -> None:
    """The generate flag of `devops config set` takes the generator that the push reads (#3998)."""
    from devops_cli.k8s.cluster_secrets import generator_for_option, generator_option_names

    table = load_cluster_secrets_table(k8s_dir=FIXTURES)
    (service,) = [secret for secret in table if secret.ref == "llm/valkey-auth"]
    (token,) = service.entries
    assert (
        generator_for_option("valkey.password", table=table) is token.generator,
        generator_for_option("valkey.password", table=table),
        generator_for_option("gemini.api_key", table=table),
        generator_option_names(table=table),
    ) == (
        True,
        SecretGenerator("hex", 32),
        None,
        (
            "grafana.password",
            "mcp.token",
            "qdrant.api_key",
            "qdrant.read_only_api_key",
            "roadmap.brain.token",
            "service.api.cli_token",
            "valkey.password",
        ),
    )


def test_the_mcp_token_is_one_managed_credential_for_three_keys() -> None:
    """The server accepts one bearer token, so the key of the server and the key of each client
    job read one keyring entry."""
    from devops_cli.config.env import credential, get_all_env_var_specs
    from devops_cli.k8s.cluster_secrets import SecretKeyRef
    from devops_cli.security.secrets import build_secret_registry

    server = next(s for s in CLUSTER_SECRETS if s.ref == "devops/mcp-server")
    devops = next(s for s in CLUSTER_SECRETS if s.ref == "devops/devops-cli")
    token = next(e for e in server.entries if e.key == "DEVOPS_CLI_MCP_TOKEN")
    clients = {
        e.key: e
        for e in devops.entries
        if e.key in {"DEVOPS_CLI_MCP_STAGE_TOKEN", "DEVOPS_CLI_MCP_IMPLEMENT_TOKEN"}
    }
    specs = {spec.option_key for spec in get_all_env_var_specs() if spec.is_secret}
    source = KeyringSource("mcp_token", "mcp.token")
    assert (
        token.source,
        {key: (e.source, e.required, e.generator, e.adopt_from) for key, e in clients.items()},
        credential("mcp.token").env_vars,
        "mcp.token" in specs,
        build_secret_registry()["mcp.token"].env_vars,
        option_env_vars()["mcp.token"],
    ) == (
        source,
        {
            key: (source, False, None, SecretKeyRef("devops", "mcp-server", "DEVOPS_CLI_MCP_TOKEN"))
            for key in ("DEVOPS_CLI_MCP_STAGE_TOKEN", "DEVOPS_CLI_MCP_IMPLEMENT_TOKEN")
        },
        ("DEVOPS_CLI_MCP_TOKEN",),
        True,
        ("DEVOPS_CLI_MCP_TOKEN",),
        "DEVOPS_CLI_MCP_TOKEN",
    )


def test_the_infra_ssh_key_is_one_typed_managed_credential_that_restarts_nothing() -> None:
    """The `infra-drift` Workflow mounts key `id_ed25519` of Secret devops/infra-ssh-key as its
    Ansible SSH key (#7428). A person stores the private key with `devops config set
    infra.ssh_private_key --from-file`, so the push makes none. Each Workflow pod mounts the
    Secret at its start, so no workload restarts. A push with no key skips the Secret and does
    not stop the push of the other Secrets of the stack."""
    (row,) = [secret for secret in CLUSTER_SECRETS if secret.ref == INFRA_SSH_KEY]
    assert (
        (row.stack, row.restarts, row.secret_type),
        [(e.key, e.source, e.required, e.generator, e.adopt_from) for e in row.entries],
        "infra.ssh_private_key" in secret_keys(),
        keyring_names()["infra.ssh_private_key"],
        option_env_vars()["infra.ssh_private_key"],
    ) == (
        ("devops", (), "Opaque"),
        [
            (
                "id_ed25519",
                KeyringSource(INFRA_SSH_KEYRING, "infra.ssh_private_key", multi_line=True),
                False,
                None,
                None,
            )
        ],
        True,
        INFRA_SSH_KEYRING,
        "DEVOPS_CLI_INFRA_SSH_PRIVATE_KEY",
    )


def test_the_infra_ssh_key_plan_names_the_secret_and_its_key_and_writes_nothing(
    cluster: FakeCluster, monkeypatch: pytest.MonkeyPatch, keyring_store: FakeKeyring
) -> None:
    backend = _install(
        monkeypatch,
        cluster,
        keyring_store,
        values={**FULL_KEYRING, INFRA_SSH_KEYRING: INFRA_SSH_PEM},
    )
    result = _push("--only", INFRA_SSH_KEY, "--plan")
    output = " ".join(result.output.split())
    assert (
        result.exit_code,
        f"{INFRA_SSH_KEY}: id_ed25519 (keyring {INFRA_SSH_KEYRING}) would create; would restart: "
        "none" in output,
        "wrote nothing" in output,
        INFRA_SSH_PEM.splitlines()[1] in result.output,
        {tuple(c[:2]) for c in (call.argv for call in cluster.calls)},
        backend.writes,
    ) == (0, True, True, False, {("kubectl", "get")}, {}), result.output


def test_the_gitea_dry_run_lists_its_secret_and_restart_with_no_value() -> None:
    result = _push("--stack", "gitea", "--dry-run")
    output = result.output
    order = [
        "kubectl get namespace gitea --ignore-not-found -o name --context test-ctx",
        "kubectl get secret/gitea-admin -n gitea --ignore-not-found --show-managed-fields -o json",
        "keyring read devops-cli/gitea_admin_password",
        "kubectl apply --server-side --field-manager=devops-cli --force-conflicts -f -",
        "kubectl get deployment/gitea -n gitea --ignore-not-found -o name",
        "kubectl rollout restart deployment/gitea -n gitea",
    ]
    positions = [output.find(text) for text in order]
    assert (
        result.exit_code,
        -1 in positions,
        positions == sorted(positions),
        '"password": "<base64 of keyring gitea_admin_password>"' in output,
        "no request was made" in output,
    ) == (0, False, True, True, True), output


def test_the_notifier_values_are_two_settings_and_a_managed_credential() -> None:
    notifier = next(s for s in load_cluster_secrets_table() if s.ref == NOTIFIER)
    assert (
        [(e.key, e.source, e.required, e.generator) for e in notifier.entries],
        notifier.restarts,
        sorted(set(ArgoCDConfig.model_fields) - {"url", "root_applications"}),
        option_env_vars()["argocd.github_app_id"],
        option_env_vars()["argocd.github_app_installation_id"],
        option_env_vars()["argocd.github_app_private_key"],
        keyring_names()["argocd.github_app_private_key"],
        "argocd.github_app_private_key" in secret_keys(),
        "argocd.github_app_id" in secret_keys(),
    ) == (
        [
            ("github-appID", SettingSource("argocd.github_app_id"), True, None),
            (
                "github-installationID",
                SettingSource("argocd.github_app_installation_id"),
                True,
                None,
            ),
            (
                "github-privateKey",
                KeyringSource(NOTIFIER_KEYRING, "argocd.github_app_private_key", multi_line=True),
                True,
                None,
            ),
            (
                "mattermost-deploys-url",
                DerivedSource(
                    f"{CONST_K8S_MATTERMOST_URL}/hooks/{{hook}}",
                    {"hook": KeyringSource("mattermost_deploys_hook", "mattermost.deploys_hook")},
                ),
                False,
                None,
            ),
        ],
        (),
        ["github_app_id", "github_app_installation_id"],
        "DEVOPS_CLI_ARGOCD_GITHUB_APP_ID",
        "DEVOPS_CLI_ARGOCD_GITHUB_APP_INSTALLATION_ID",
        "DEVOPS_CLI_ARGOCD_GITHUB_APP_PRIVATE_KEY",
        NOTIFIER_KEYRING,
        True,
        False,
    )


def test_the_notifier_plan_names_each_key_and_its_source_with_no_value(
    cluster: FakeCluster, monkeypatch: pytest.MonkeyPatch, keyring_store: FakeKeyring
) -> None:
    cluster.namespaces.add("argocd")
    _install(
        monkeypatch,
        cluster,
        keyring_store,
        values={**FULL_KEYRING, NOTIFIER_KEYRING: NOTIFIER_PEM},
    )
    _notifier_settings(monkeypatch)
    result = _push("--only", NOTIFIER, "--plan")
    output = " ".join(result.output.split())
    assert (
        result.exit_code,
        "github-appID (setting argocd.github_app_id) would create" in output,
        "github-installationID (setting argocd.github_app_installation_id) would create" in output,
        f"github-privateKey (keyring {NOTIFIER_KEYRING}) would create" in output,
        [v for v in (NOTIFIER_PEM.splitlines()[1], NOTIFIER_APP_ID) if v in result.output],
        cluster.applies(),
    ) == (0, True, True, True, [], []), result.output


def test_the_notifier_dry_run_names_the_keys_with_placeholders_and_runs_nothing(
    cluster: FakeCluster,
) -> None:
    result = _push("--only", NOTIFIER, "--dry-run")
    output = result.output
    assert (
        result.exit_code,
        '"github-appID": "<base64 of setting argocd.github_app_id>"' in output,
        f'"github-privateKey": "<base64 of keyring {NOTIFIER_KEYRING}>"' in output,
        "no request was made" in output,
        cluster.calls,
    ) == (0, True, True, True, []), output


def test_plan_reads_only_and_prints_states_without_values(
    cluster: FakeCluster, monkeypatch: pytest.MonkeyPatch, keyring_store: FakeKeyring
) -> None:
    backend = _install(monkeypatch, cluster, keyring_store, values={"qdrant_api_key": QDRANT_KEY})
    cluster.add_secret("llm", "llm-gateway-secrets", {"master-key": "sk-live-gateway-0003"})
    result = _push("--stack", "llm", "--plan")
    output = " ".join(result.output.split())
    assert (
        result.exit_code,
        {tuple(c[:2]) for c in (call.argv for call in cluster.calls)},
        backend.writes,
        "master-key (keyring llm_gateway_master_key) would adopt" in output,
        "VALKEY_PASSWORD (keyring valkey_password) would generate" in output,
        "api-key (keyring qdrant_api_key) would create" in output,
        "read the keyring and the cluster (context test-ctx); wrote nothing" in output,
        "sk-live-gateway-0003" in output or QDRANT_KEY in output,
    ) == (0, {("kubectl", "get")}, {}, True, True, True, True, False)


def test_dry_run_makes_no_request_and_prints_the_requests_in_order() -> None:
    result = _push("--stack", "llm", "--dry-run")
    output = result.output
    order = [
        "keyring read devops-cli/keyring-unlock-probe",
        "kubectl get namespace llm --ignore-not-found -o name --context test-ctx",
        "kubectl get secret/llm-gateway-secrets -n llm --ignore-not-found --show-managed-fields -o json",
        "keyring read devops-cli/llm_gateway_master_key",
        "keyring write devops-cli/llm_gateway_master_key",
        "kubectl apply --server-side --field-manager=devops-cli --force-conflicts -f -",
        "kubectl annotate secret/llm-gateway-secrets -n llm "
        "kubectl.kubernetes.io/last-applied-configuration-",
        "kubectl get deployment/llm-gateway -n llm --ignore-not-found -o name",
        "kubectl rollout restart deployment/llm-gateway -n llm",
    ]
    positions = [output.find(text) for text in order]
    assert (
        result.exit_code,
        result.exception,
        -1 in positions,
        positions == sorted(positions),
        "no request was made" in output,
    ) == (0, None, False, True, True), output


def test_dry_run_wins_over_plan() -> None:
    result = _push("--only", "llm/qdrant-api-key", "--plan", "--dry-run")
    assert (result.exit_code, "no request was made" in result.output) == (0, True)


def test_dry_run_returns_the_push_result_type_marked_as_a_dry_run() -> None:
    result = run_push(CLUSTER_SECRETS, PushOptions(context="test-ctx"), mode=PushMode.DRY_RUN)
    assert (
        type(result),
        result.dry_run,
        result.plan,
        bool(result.requests),
    ) == (PushResult, True, None, True)


def test_the_dry_run_lists_exactly_the_requests_a_push_then_makes(
    cluster: FakeCluster, stub_keyring: FakeKeyring
) -> None:
    selected, _ = secrets_by_ref(["llm/qdrant-api-key", "devops/devops-cli"])
    options = PushOptions(context="test-ctx", strict_namespaces=True)
    holds = {
        "every selected namespace exists",
        "every selected namespace exists and the push creates or changes live llm/qdrant-api-key's data",
        "every selected namespace exists and the push creates or changes live devops/devops-cli's data",
    }
    requests = dry_run_push(selected, options).requests
    planned = [r for r in requests if not r.condition or r.condition in holds]
    stub_keyring.values["service_github_app_webhook_secret"] = "service-secrets-value-0001"
    stub_keyring.values["firecrawl_api_key"] = "firecrawl-secrets-value-0001"
    stub_keyring.values["mcp_token"] = "mcp-secrets-value-0001"
    result = _push("--only", "llm/qdrant-api-key", "--only", "devops/devops-cli")
    planned_apply = json.loads(next(r.stdin for r in planned if r.stdin) or "{}")
    applied = cluster.applied_items()
    assert result.exit_code == 0, result.output
    assert (
        [_context_free(r.argv) for r in planned if r.argv],
        [r.target for r in planned if r.method == "keyring read"],
        [{**i, "data": sorted(i["data"])} for i in planned_apply["items"]],
        sorted(v[:1] + v[-1:] for i in planned_apply["items"] for v in i["data"].values()),
    ) == (
        [call.argv for call in cluster.calls],
        [f"devops-cli/{key}" for key in stub_keyring.reads],
        [{**i, "data": sorted(i["data"])} for i in applied],
        ["<>"] * 16,
    )


def test_the_dry_run_lists_no_keyring_write_for_a_key_that_never_adopts() -> None:
    """The token keys of devops/mcp-server never adopt a live value and have no generator, so a
    push never writes their keyring entries (#9778). A push can generate the MCP token, so its
    write stays in the list."""
    selected, _ = secrets_by_ref(["devops/mcp-server"])
    requests = dry_run_push(selected, PushOptions(context="test-ctx")).requests
    assert [r.target for r in requests if r.method == "keyring write"] == ["devops-cli/mcp_token"]


def test_the_dry_run_names_the_live_value_that_a_token_key_keeps() -> None:
    """With an empty keyring entry, a token key of devops/mcp-server keeps its live value, so the
    applied Secret of the dry run names it (#9778)."""
    output = _push("--only", "devops/mcp-server", "--dry-run").output
    assert (
        '"DEVOPS_CLI_ARGOCD_TOKEN": "<base64 of keyring argocd_mcp_token, else of the live '
        'value, else left out>"' in output
    )


@pytest.mark.parametrize(
    ("adopt", "generator", "writes"),
    [
        pytest.param(True, None, ["devops-cli/example_token"], id="adopts"),
        pytest.param(False, SecretGenerator("hex", 32), ["devops-cli/example_token"], id="makes"),
        pytest.param(False, None, [], id="neither"),
    ],
)
def test_the_dry_run_lists_a_keyring_write_only_for_a_key_that_can_get_a_value(
    adopt: bool, generator: SecretGenerator | None, writes: list[str]
) -> None:
    """A push stores a keyring value that it adopts or generates, so the dry run lists the write
    of a key that adopts or has a generator, and of no other key (#9778)."""
    secret = ClusterSecret(
        namespace="example",
        name="example",
        stack="devops",
        entries=(
            SecretEntry(
                "TOKEN",
                KeyringSource("example_token"),
                required=False,
                generator=generator,
                adopt=adopt,
            ),
        ),
    )
    requests = dry_run_push([secret], PushOptions(context="test-ctx")).requests
    assert [r.target for r in requests if r.method == "keyring write"] == writes


def test_the_dry_run_lists_the_rollout_status_of_each_restart_it_lists(
    cluster: FakeCluster, stub_keyring: FakeKeyring
) -> None:
    """A push waits for each workload it restarts, so the dry run lists that request too, in the
    order of the real push."""
    cluster.workloads = {("llm", "deployment/valkey-devops")}
    selected, _ = secrets_by_ref(["llm/valkey-devops-auth"])
    options = PushOptions(context="test-ctx", strict_namespaces=True)
    holds = {
        "every selected namespace exists",
        "every selected namespace exists and the push creates or changes live "
        "llm/valkey-devops-auth's data",
        "every selected namespace exists and the push creates or changes live "
        "llm/valkey-devops-auth's data and deployment/valkey-devops exists",
    }
    requests = dry_run_push(selected, options).requests
    planned = [
        _context_free(request.argv)
        for request in requests
        if request.argv and (not request.condition or request.condition in holds)
    ]
    result = _push("--only", "llm/valkey-devops-auth")
    assert result.exit_code == 0, result.output
    assert planned == [call.argv for call in cluster.calls]
    assert planned[-2:] == [
        ["kubectl", "rollout", "restart", "deployment/valkey-devops", "-n", "llm"],
        [
            "kubectl",
            "rollout",
            "status",
            "deployment/valkey-devops",
            "-n",
            "llm",
            "--timeout=180s",
        ],
    ]


def test_the_dry_run_with_no_restart_lists_no_rollout_status() -> None:
    """`--no-restart` runs no restart, so the dry run lists no restart and no wait."""
    selected, _ = secrets_by_ref(["llm/valkey-devops-auth"])
    requests = dry_run_push(selected, PushOptions(context="test-ctx", restart=False)).requests
    assert [request.argv for request in requests if request.argv[1:2] == ("rollout",)] == []


def test_the_dry_run_names_the_conditional_requests_and_holds_no_value() -> None:
    selected, _ = secrets_by_ref(["devops/devops-cli"])
    requests = dry_run_push(selected, PushOptions(rotate=True)).requests
    text = "\n".join(f"{r.line()}\n{r.stdin or ''}" for r in requests)
    applied = json.loads(next(r.stdin for r in requests if r.stdin) or "{}")["items"][0]
    assert (
        [
            r.condition
            for r in requests
            if r.argv[1:3] == ("get", "secret/devops-cli")
            or r.argv[1:3] == ("get", "secret/llm-gateway-secrets")
        ],
        [r.target for r in requests if r.method == "keyring read"][1:2],
        applied["data"][APP_KEY_ENTRY],
        [r.argv[:1] for r in requests if r.argv[:1] == ("gh",)],
        "GH_TOKEN" in text,
        any(v in text for v in FULL_KEYRING.values()),
    ) == (
        [
            "namespace devops exists",
        ],
        ["devops-cli/service_github_app_private_key"],
        "<base64 of keyring service_github_app_private_key>",
        [],
        False,
        False,
    )


def test_setting_and_literal_sources_feed_rows_later_items_add(
    cluster: FakeCluster, stub_keyring: FakeKeyring, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DEVOPS_CLI_K8S_DOMAIN", "example.com")
    row = ClusterSecret(
        "devops",
        "example-creds",
        "devops",
        (
            SecretEntry("url", LiteralSource("https://example.com/repo.git")),
            SecretEntry("domain", SettingSource("k8s.domain")),
            SecretEntry("slug", SettingSource("service.github_app.slug"), required=False),
        ),
    )
    plan = plan_push([row], PushOptions(context="test-ctx"))
    assert [(e.entry.key, e.state.value, e.value) for e in plan.secrets[0].entries] == [
        ("url", "created", "https://example.com/repo.git"),
        ("domain", "created", "example.com"),
        ("slug", "skipped", None),
    ]


def test_plan_reprs_hold_no_value(cluster: FakeCluster, stub_keyring: FakeKeyring) -> None:
    leaked = {
        "kubectl.kubernetes.io/last-applied-configuration": json.dumps(
            {"stringData": {"api-key": "live-annotation-value-0001"}}
        )
    }
    cluster.add_secret(
        "llm", "qdrant-api-key", {"api-key": "live-qdrant-value-0004"}, annotations=leaked
    )
    table = load_cluster_secrets_table()
    qdrant_row = [s for s in table if s.ref == "llm/qdrant-api-key"]
    plan = plan_push(qdrant_row, PushOptions(context="test-ctx", rotate=True))
    text = repr(plan)
    assert (
        plan.secrets[0].leaked_annotation(),
        [
            v
            for v in ("live-annotation-value-0001", "live-qdrant-value-0004", QDRANT_KEY)
            if v in text
        ],
    ) == (True, [])


def test_plan_lists_the_workloads_a_changed_secret_would_restart(
    cluster: FakeCluster, stub_keyring: FakeKeyring
) -> None:
    cluster.add_secret("llm", "qdrant-api-key", {"legacy": "kept-by-another-manager"})
    cluster.add_secret("llm", "valkey-auth", {"VALKEY_PASSWORD": CACHE_PASSWORD})
    cluster.workloads = {("llm", "statefulset/qdrant"), ("llm", "deployment/valkey")}
    result = _push("--only", "llm/qdrant-api-key", "--only", "llm/valkey-auth", "--plan")
    output = " ".join(result.output.split())
    assert (
        result.exit_code,
        "api-key (keyring qdrant_api_key) would create, read-only-api-key (keyring qdrant_read_only_api_key) would create; would restart: statefulset/qdrant"
        in output,
        "VALKEY_PASSWORD (keyring valkey_password) unchanged; would restart: none" in output,
        {tuple(c[:2]) for c in (call.argv for call in cluster.calls)},
    ) == (0, True, True, {("kubectl", "get")})


def test_plan_lists_the_workloads_a_created_secret_would_restart(
    cluster: FakeCluster, stub_keyring: FakeKeyring
) -> None:
    cluster.workloads = {("llm", "statefulset/qdrant")}
    result = _push("--only", "llm/qdrant-api-key", "--plan")
    output = " ".join(result.output.split())
    assert (
        result.exit_code,
        "would create" in output,
        "would restart: statefulset/qdrant" in output,
        {tuple(c[:2]) for c in (call.argv for call in cluster.calls)},
    ) == (0, True, True, {("kubectl", "get")})


def test_dry_run_names_create_or_change_as_restart_condition() -> None:
    result = _push("--stack", "llm", "--dry-run")
    assert (
        result.exit_code,
        "the push creates or changes live llm/llm-gateway-secrets's data" in result.output,
        "kubectl rollout restart deployment/llm-gateway -n llm" in result.output,
    ) == (0, True, True)


def test_the_plan_and_the_dry_run_name_a_derived_entry_with_no_value(
    cluster: FakeCluster, monkeypatch: pytest.MonkeyPatch, keyring_store: FakeKeyring
) -> None:
    db_value = "keyring-db-value-0001"
    _install(monkeypatch, cluster, keyring_store, values={DB_KEY: db_value})
    requests = dry_run_push([_db_row()], PushOptions()).requests
    calls_of_the_dry_run = list(cluster.calls)
    line = secret_line(plan_push([_db_row()], PushOptions()).secrets[0], preview=True)
    applied = json.loads(next(r.stdin for r in requests if r.stdin) or "{}")["items"][0]
    text = "\n".join(f"{r.line()}\n{r.stdin or ''}" for r in requests)
    assert (
        calls_of_the_dry_run,
        line,
        (applied["type"], applied["data"]["DSN"]),
        [r.target for r in requests if r.method == "keyring write"],
        db_value in line + text,
    ) == (
        [],
        "devops/example-db: username (literal) would create, password (keyring "
        "example_db_password) would create, DSN (derived from literal, keyring "
        "example_db_password) would create; would restart: none",
        (
            "kubernetes.io/basic-auth",
            "<base64 of derived from literal, keyring example_db_password>",
        ),
        ["devops-cli/example_db_password"],
        False,
    )


def test_the_dry_run_lists_the_derived_reads_where_the_push_makes_them(
    cluster: FakeCluster, monkeypatch: pytest.MonkeyPatch, keyring_store: FakeKeyring
) -> None:
    from devops_cli.k8s.secret_push import execute_push

    rows = [
        _hook_row(KeyringSource("example_hook")),
        ClusterSecret(
            "devops",
            "example-token",
            "devops",
            (SecretEntry("token", KeyringSource("example_token")),),
        ),
    ]
    backend = _install(
        monkeypatch,
        cluster,
        keyring_store,
        values={"example_hook": "hook-value-0001", "example_token": "token-value-0001"},
    )
    options = PushOptions(context="test-ctx", strict_namespaces=True)
    requests = dry_run_push(rows, options).requests
    planned = [r for r in requests if r.condition in ("", "every selected namespace exists")]
    execute_push(plan_push(rows, options), options)
    assert (
        [_context_free(r.argv) for r in planned if r.argv],
        [r.target for r in planned if r.method == "keyring read"],
    ) == (
        [call.argv for call in cluster.calls],
        [f"devops-cli/{key}" for key in backend.reads],
    )
    assert backend.reads[-2:] == ["example_token", "example_hook"]


def test_keyring_only_keys_count_the_keyring_inputs_of_a_derived_entry() -> None:
    rows = [_db_row(), _hook_row(KeyringSource("example_hook"))]
    assert keyring_only_keys(rows) == frozenset({DB_KEY, "example_hook"})


def test_mattermost_db_secret_plan_and_dsn_shape() -> None:
    """The database Secret row has basic-auth type and DSN parses to valid connection URL (#1391)."""
    import urllib.parse

    from devops_cli.k8s.cluster_secrets import (
        MATTERMOST_DB_AUTH_KEY,
        DerivedSource,
        keyring_only_keys,
    )

    table = load_cluster_secrets_table()
    (secret,) = [s for s in table if s.ref == "mattermost/mattermost-db"]
    assert (secret.secret_type, secret.stack, secret.restarts) == (
        "kubernetes.io/basic-auth",
        "chat",
        (),
    )
    assert MATTERMOST_DB_AUTH_KEY in keyring_only_keys(table)

    entries = {e.key: e for e in secret.entries}
    dsn_source = entries["DB_CONNECTION_STRING"].source
    assert isinstance(dsn_source, DerivedSource)

    test_user = "mattermost"
    test_pw = "pass/word@123"
    resolved_inputs = {
        "username": urllib.parse.quote(test_user, safe=""),
        "password": urllib.parse.quote(test_pw, safe=""),
    }
    dsn = dsn_source.template.format(**resolved_inputs)
    split = urllib.parse.urlsplit(dsn)
    assert (
        split.scheme,
        urllib.parse.unquote(split.username or ""),
        urllib.parse.unquote(split.password or ""),
        split.hostname,
        split.port,
        split.path,
    ) == (
        "postgres",
        test_user,
        test_pw,
        "mattermost-db-rw.mattermost.svc.cluster.local",
        5432,
        "/mattermost",
    )


def test_alertmanager_mattermost_secret_plan_and_derived_url() -> None:
    """The Alertmanager Mattermost Secret row has infra stack and derived webhook URL (#1392)."""
    from devops_cli.config.constants import CONST_K8S_MATTERMOST_URL
    from devops_cli.k8s.cluster_secrets import DerivedSource

    (secret,) = [
        s for s in load_cluster_secrets_table() if s.ref == "monitoring/alertmanager-mattermost"
    ]
    assert (secret.secret_type, secret.stack, secret.restarts) == (
        "Opaque",
        "infra",
        (),
    )
    entries = {e.key: e for e in secret.entries}
    assert not entries["url"].required
    url_source = entries["url"].source
    assert isinstance(url_source, DerivedSource)
    assert url_source.template == f"{CONST_K8S_MATTERMOST_URL}/hooks/{{hook}}"
    assert url_source.inputs["hook"].option == "mattermost.alerts_hook"


def _acl_row(*, value_prefix: str = "") -> ClusterSecret:
    """A Secret whose `users.acl` is derived from the keyring password."""
    acl = DerivedSource("user app on >{password}", {"password": KeyringSource(DB_KEY)})
    return ClusterSecret(
        "devops",
        "example-acl",
        "devops",
        (SecretEntry("users.acl", acl, value_prefix=value_prefix),),
    )


def test_a_blocking_key_is_not_listed_as_removed(
    cluster: FakeCluster, monkeypatch: pytest.MonkeyPatch, keyring_store: FakeKeyring
) -> None:
    """A live key whose plan entry is in a blocking state is no removal: the push refuses the
    Secret while a key differs, is missing or is invalid, so the plan shows the row state only
    (#10383)."""
    backend = _install(monkeypatch, cluster, keyring_store, values={DB_KEY: "db-value-0001"})
    cluster.add_secret(
        "devops", "example-acl", {"users.acl": "user app on >old-value"}, manager="devops-cli"
    )
    differs = plan_push([_acl_row()], PushOptions(context="test-ctx")).secrets[0]
    backend.values.clear()
    missing = plan_push([_acl_row()], PushOptions(context="test-ctx")).secrets[0]
    backend.values[DB_KEY] = "db-value-0001"
    invalid = plan_push([_acl_row(value_prefix="!")], PushOptions(context="test-ctx")).secrets[0]
    lines = [secret_line(plan, preview=True) for plan in (differs, missing, invalid)]
    assert (
        [
            (
                plan.entries[0].state,
                plan.removed_keys(),
                "users.acl (no row) would remove" in line,
            )
            for plan, line in zip((differs, missing, invalid), lines, strict=True)
        ]
    ) == [
        (EntryState.DIFFERS, (), False),
        (EntryState.MISSING, (), False),
        (EntryState.INVALID, (), False),
    ], lines


def test_a_key_with_no_row_stays_in_the_removed_keys(
    cluster: FakeCluster, monkeypatch: pytest.MonkeyPatch, keyring_store: FakeKeyring
) -> None:
    """A live key with no row in the table is still a removal (#10383)."""
    _install(monkeypatch, cluster, keyring_store, values={DB_KEY: "db-value-0001"})
    cluster.add_secret(
        "devops",
        "example-acl",
        {"users.acl": "user app on >db-value-0001", "legacy": "old-value"},
        manager="devops-cli",
    )
    plan = plan_push([_acl_row()], PushOptions(context="test-ctx")).secrets[0]
    line = secret_line(plan, preview=True)
    assert (
        plan.removed_keys(),
        "legacy (no row) would remove" in line,
        "users.acl (no row)" in line,
    ) == (("legacy",), True, False)


def test_qdrant_research_token_secret_plan_uses_scoped_jwt_source() -> None:
    """`devops/qdrant-research-token` derives an HS256 JWT scoped to rw on `devops_research` (#4015)."""
    from devops_cli.k8s.cluster_secrets import OPTIONAL_FEATURE_SECRETS, QdrantJwtSource

    (secret,) = [s for s in load_cluster_secrets_table() if s.ref == "devops/qdrant-research-token"]
    assert "devops/qdrant-research-token" in OPTIONAL_FEATURE_SECRETS
    assert (secret.secret_type, secret.stack, tuple(map(str, secret.restarts))) == (
        "Opaque",
        "devops",
        ("deployment/roadmap-service",),
    )
    entries = {e.key: e for e in secret.entries}
    source = entries["api-key"].source
    assert isinstance(source, QdrantJwtSource)
    assert (source.collection, source.access) == ("devops_research", "rw")
    assert source.inputs["signing_key"].key == "qdrant_api_key"
