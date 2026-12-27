"""The cluster Secret push: workstation keyring to cluster.

Offline: a stub keyring backend and a fake cluster standing in for process execution,
so every argv, stdin, and environment a child sees is recorded and verified.
"""

from __future__ import annotations

import base64
import json
import logging
import re
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import quote, unquote, urlsplit

import pytest
import typer
from click.testing import CliRunner
from keyring.backends.fail import Keyring as FailKeyring

from devops_cli.commands.k8s.cluster_secret_push import push_for_stacks, push_secrets, run_push
from devops_cli.config.settings import reset_settings_cache
from devops_cli.exceptions.k8s import ClusterSecretWriteError
from devops_cli.k8s.cluster_secrets import (
    CLUSTER_SECRETS,
    DEVOPS_CACHE_VALKEY_AGENT_KEY,
    DEVOPS_CACHE_VALKEY_AUTH_KEY,
    DEVOPS_CACHE_VALKEY_BRAIN_KEY,
    DEVOPS_CACHE_VALKEY_METRICS_KEY,
    DEVOPS_CACHE_VALKEY_SWEEP_KEY,
    LLM_GATEWAY_MASTER_KEY,
    ROADMAP_API_CLI_AUTH_KEY,
    ROADMAP_API_GRAFANA_AUTH_KEY,
    ROADMAP_API_STARTPAGE_AUTH_KEY,
    ClusterSecret,
    DerivedSource,
    KeyringSource,
    LiteralSource,
    SecretEntry,
    SecretGenerator,
    load_cluster_secrets_table,
    secrets_by_ref,
)
from devops_cli.k8s.secret_push import (
    PushMode,
    PushOptions,
    PushResult,
    _store_hint,
    dry_run_push,
    execute_push,
    plan_push,
)
from tests.support.cluster_secret_fakes import (
    APP_KEY,
    APP_KEY_ENTRY,
    FakeCluster,
)
from tests.support.fakes.keyring import FakeKeyring
from tests.support.fakes.process import ProcessAnswer, ProcessCall, ProcessFake

if TYPE_CHECKING:
    from tests.support.fakes.otlp import FakeCollector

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
DEVOPS_CACHE_SWEEP_PASSWORD = "devops-cache-sweep-value-0001"
DEVOPS_CACHE_BRAIN_PASSWORD = "devops-cache-brain-value-0001"
DEVOPS_CACHE_AGENT_PASSWORD = "devops-cache-agent-value-0001"
DEVOPS_CACHE_METRICS_PASSWORD = "devops-cache-metrics-value-0001"
TUNNEL_TOKEN = "tunnel-keyring-value-0001"
SEARXNG_SECRET = "searxng-keyring-value-0001"
SEARXNG_METRICS_PASSWORD = "searxng-metrics-keyring-value-0001"
MCP_TOKEN = "mcp-keyring-value-0001"
ROADMAP_API_GRAFANA_VALUE = "roadmap-api-grafana-value-0001"
ROADMAP_API_STARTPAGE_VALUE = "roadmap-api-startpage-value-0001"
ROADMAP_API_CLI_VALUE = "roadmap-api-cli-value-0001"
ROADMAP_API_KEYS = (
    ROADMAP_API_GRAFANA_AUTH_KEY,
    ROADMAP_API_STARTPAGE_AUTH_KEY,
    ROADMAP_API_CLI_AUTH_KEY,
)
# The keyring entries of the users of valkey-roadmap, whose passwords a push generates (#7294).
VALKEY_ROADMAP_KEYS = (
    "valkey_roadmap_brain",
    "valkey_roadmap_brainmcp",
    "valkey_roadmap_agent",
    "valkey_roadmap_metrics",
    "valkey_roadmap_router",
    "valkey_roadmap_sweep",
)
FULL_KEYRING = {
    LLM_GATEWAY_MASTER_KEY: GATEWAY_KEY,
    "qdrant_api_key": QDRANT_KEY,
    "qdrant_read_only_api_key": QDRANT_READ_ONLY_KEY,
    "valkey_password": CACHE_PASSWORD,
    DEVOPS_CACHE_VALKEY_AUTH_KEY: DEVOPS_CACHE_PASSWORD,
    DEVOPS_CACHE_VALKEY_SWEEP_KEY: DEVOPS_CACHE_SWEEP_PASSWORD,
    DEVOPS_CACHE_VALKEY_BRAIN_KEY: DEVOPS_CACHE_BRAIN_PASSWORD,
    DEVOPS_CACHE_VALKEY_AGENT_KEY: DEVOPS_CACHE_AGENT_PASSWORD,
    DEVOPS_CACHE_VALKEY_METRICS_KEY: DEVOPS_CACHE_METRICS_PASSWORD,
    "cloudflare_tunnel_token": TUNNEL_TOKEN,
    "service_github_app_private_key": APP_KEY,
    "searxng_secret_key": SEARXNG_SECRET,
    "searxng_metrics_password": SEARXNG_METRICS_PASSWORD,
    "mcp_token": MCP_TOKEN,
    ROADMAP_API_GRAFANA_AUTH_KEY: ROADMAP_API_GRAFANA_VALUE,
    ROADMAP_API_STARTPAGE_AUTH_KEY: ROADMAP_API_STARTPAGE_VALUE,
    ROADMAP_API_CLI_AUTH_KEY: ROADMAP_API_CLI_VALUE,
}
TABLE_REFS = {secret.ref for secret in CLUSTER_SECRETS}

NOTIFIER = "argocd/argocd-notifications-secret"
NOTIFIER_KEYRING = "argocd_github_app_private_key"
NOTIFIER_PEM = "-----BEGIN TEST KEY-----\nnotifier-key-body-0001\n-----END TEST KEY-----\n"
NOTIFIER_APP_ID = "123456"
NOTIFIER_INSTALLATION_ID = "7890123"

INFRA_SSH_KEY = "devops/infra-ssh-key"
INFRA_SSH_KEYRING = "infra_ssh_private_key"
# OpenSSH refuses a private key whose last line has no newline, so the push keeps it.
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


def _set_raw(cluster: FakeCluster, namespace: str, name: str, key: str, raw: bytes) -> None:
    cluster.secrets[(namespace, name)]["data"][key] = base64.b64encode(raw).decode()


def _db_row(*, dsn_first: bool = False) -> Any:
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
    from devops_cli.config.constants import CONST_K8S_MATTERMOST_URL

    url = DerivedSource(f"{CONST_K8S_MATTERMOST_URL}/hooks/{{hook}}", {"hook": hook})
    return ClusterSecret(
        "devops", "example-hook", "devops", (SecretEntry("url", url, required=required),)
    )


def _token_row() -> Any:
    return ClusterSecret(
        "devops", "example-token", "devops", (SecretEntry("token", KeyringSource("example_token")),)
    )


def _entry_states(plan: Any) -> list[tuple[str, str]]:
    return [(entry.entry.key, entry.state.value) for entry in plan.secrets[0].entries]


def test_the_notifier_secret_gets_the_ids_and_the_pem_key_byte_for_byte(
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
    result = _push("--only", NOTIFIER)
    assert (
        result.exit_code,
        cluster.live_data("argocd", "argocd-notifications-secret"),
        cluster.commands("kubectl", "rollout"),
        [v for v in (NOTIFIER_PEM.splitlines()[1], NOTIFIER_APP_ID) if v in result.output],
    ) == (
        0,
        {
            "github-appID": NOTIFIER_APP_ID,
            "github-installationID": NOTIFIER_INSTALLATION_ID,
            "github-privateKey": NOTIFIER_PEM,
        },
        [],
        [],
    ), result.output


def test_the_infra_ssh_key_secret_gets_the_private_key_byte_for_byte_and_restarts_nothing(
    cluster: FakeCluster, monkeypatch: pytest.MonkeyPatch, keyring_store: FakeKeyring
) -> None:
    _install(
        monkeypatch,
        cluster,
        keyring_store,
        values={**FULL_KEYRING, INFRA_SSH_KEYRING: INFRA_SSH_PEM},
    )
    result = _push("--only", INFRA_SSH_KEY)
    assert (
        result.exit_code,
        cluster.live_data("devops", "infra-ssh-key"),
        cluster.commands("kubectl", "rollout"),
        INFRA_SSH_PEM.splitlines()[1] in result.output,
    ) == (0, {"id_ed25519": INFRA_SSH_PEM}, [], False), result.output


def test_with_no_infra_ssh_key_the_push_skips_it_and_names_the_command(
    cluster: FakeCluster, stub_keyring: FakeKeyring
) -> None:
    result = _push("--only", INFRA_SSH_KEY)
    output = " ".join(result.output.split())
    assert (
        result.exit_code,
        "devops config set infra.ssh_private_key --from-file <key-file>" in output,
        ("devops", "infra-ssh-key") in cluster.secrets,
    ) == (0, True, False), result.output


def test_with_no_notifier_value_the_push_writes_nothing_and_names_the_commands(
    cluster: FakeCluster, monkeypatch: pytest.MonkeyPatch, keyring_store: FakeKeyring
) -> None:
    cluster.namespaces.add("argocd")
    _install(monkeypatch, cluster, keyring_store)
    reset_settings_cache()
    result = _push("--only", NOTIFIER)
    output = " ".join(result.output.split())
    assert (
        result.exit_code,
        "devops config set argocd.github_app_id" in output,
        "devops config set argocd.github_app_installation_id" in output,
        "devops config set argocd.github_app_private_key --from-file <key-file>" in output,
        cluster.applies(),
    ) == (1, True, True, True, []), result.output


def test_apply_is_one_server_side_apply_of_a_list_on_stdin(
    cluster: FakeCluster, stub_keyring: FakeKeyring
) -> None:
    result = _push()
    applies = cluster.applies()
    items = cluster.applied_items()
    assert result.exit_code == 0, result.output
    assert (
        len(applies),
        applies[0].argv[:7],
        json.loads(applies[0].stdin or "{}")["kind"],
        {f"{i['metadata']['namespace']}/{i['metadata']['name']}": sorted(i["data"]) for i in items},
        [i for i in items if "stringData" in i or "annotations" in i["metadata"]],
        {i["metadata"]["labels"]["app.kubernetes.io/managed-by"] for i in items},
    ) == (
        1,
        [
            "kubectl",
            "apply",
            "--server-side",
            "--field-manager=devops-cli",
            "--force-conflicts",
            "-f",
            "-",
        ],
        "List",
        {
            "llm/llm-gateway-secrets": ["master-key"],
            "llm/qdrant-api-key": ["api-key", "read-only-api-key"],
            "llm/valkey-auth": ["VALKEY_PASSWORD"],
            "llm/valkey-devops-auth": [
                "agent",
                "brain",
                "metrics",
                "password",
                "sweep",
                "users.acl",
            ],
            "cloudflared/cloudflared-token": ["token"],
            "devops/valkey-roadmap-auth": [
                "agent",
                "brain",
                "brainmcp",
                "metrics",
                "router",
                "sweep",
                "users.acl",
            ],
            "research/searxng": ["SEARXNG_SECRET"],
            "research/searxng-metrics-auth": ["password", "username"],
            "devops/mcp-server": ["DEVOPS_CLI_MCP_TOKEN"],
            "devops/brain-mcp": [
                "DEVOPS_CLI_QDRANT_API_KEY",
                "DEVOPS_CLI_ROADMAP_BRAIN_TOKEN",
                "DEVOPS_CLI_ROADMAP_STATE_PASSWORD",
            ],
            "devops/devops-cli": [
                "DEVOPS_CLI_MCP_IMPLEMENT_TOKEN",
                "DEVOPS_CLI_MCP_STAGE_TOKEN",
                "DEVOPS_CLI_QDRANT_API_KEY",
                "DEVOPS_CLI_SERVICE_API_TOKENS",
                APP_KEY_ENTRY,
                "DEVOPS_CLI_VALKEY_PASSWORD",
                "ROADMAP_API_TOKEN_CLI",
                "ROADMAP_API_TOKEN_GRAFANA",
                "ROADMAP_API_TOKEN_STARTPAGE",
                "VALKEY_AGENT_PASSWORD",
                "VALKEY_BRAIN_PASSWORD",
                "VALKEY_SWEEP_PASSWORD",
            ],
            "devops/qdrant-api-key": ["api-key"],
            "devops/qdrant-research-token": ["api-key"],
        },
        [],
        {"devops-cli"},
    )


def test_keyring_values_without_live_secrets_are_created_and_restart_readers(
    cluster: FakeCluster, stub_keyring: FakeKeyring
) -> None:
    cluster.workloads = {("llm", "deployment/llm-gateway"), ("llm", "statefulset/qdrant")}
    result = _push()
    assert (
        result.exit_code,
        "llm/qdrant-api-key: api-key (keyring qdrant_api_key) created" in result.output,
        cluster.live_data("devops", "devops-cli"),
        sorted(cluster.commands("kubectl", "rollout")),
    ) == (
        0,
        True,
        {
            APP_KEY_ENTRY: APP_KEY,
            "DEVOPS_CLI_MCP_IMPLEMENT_TOKEN": MCP_TOKEN,
            "DEVOPS_CLI_MCP_STAGE_TOKEN": MCP_TOKEN,
            "DEVOPS_CLI_VALKEY_PASSWORD": DEVOPS_CACHE_PASSWORD,
            "VALKEY_SWEEP_PASSWORD": DEVOPS_CACHE_SWEEP_PASSWORD,
            "VALKEY_BRAIN_PASSWORD": DEVOPS_CACHE_BRAIN_PASSWORD,
            "VALKEY_AGENT_PASSWORD": DEVOPS_CACHE_AGENT_PASSWORD,
            "DEVOPS_CLI_QDRANT_API_KEY": QDRANT_READ_ONLY_KEY,
            "ROADMAP_API_TOKEN_GRAFANA": ROADMAP_API_GRAFANA_VALUE,
            "ROADMAP_API_TOKEN_STARTPAGE": ROADMAP_API_STARTPAGE_VALUE,
            "ROADMAP_API_TOKEN_CLI": ROADMAP_API_CLI_VALUE,
            "DEVOPS_CLI_SERVICE_API_TOKENS": (
                f'{{"grafana":"{ROADMAP_API_GRAFANA_VALUE}",'
                f'"startpage":"{ROADMAP_API_STARTPAGE_VALUE}",'
                f'"cli":"{ROADMAP_API_CLI_VALUE}"}}'
            ),
        },
        [
            ["kubectl", "rollout", "restart", "deployment/llm-gateway", "-n", "llm"],
            ["kubectl", "rollout", "restart", "statefulset/qdrant", "-n", "llm"],
            [
                "kubectl",
                "rollout",
                "status",
                "deployment/llm-gateway",
                "-n",
                "llm",
                "--timeout=180s",
            ],
            [
                "kubectl",
                "rollout",
                "status",
                "statefulset/qdrant",
                "-n",
                "llm",
                "--timeout=180s",
            ],
        ],
    )


def test_an_equal_live_value_is_unchanged_and_restarts_nothing(
    cluster: FakeCluster, stub_keyring: FakeKeyring
) -> None:
    cluster.add_secret(
        "llm", "qdrant-api-key", {"api-key": QDRANT_KEY, "read-only-api-key": QDRANT_READ_ONLY_KEY}
    )
    cluster.workloads = {("llm", "statefulset/qdrant")}
    result = _push("--only", "llm/qdrant-api-key")
    assert (result.exit_code, "api-key (keyring qdrant_api_key) unchanged" in result.output) == (
        0,
        True,
    )
    assert cluster.commands("kubectl", "rollout") == []


def test_a_key_added_to_an_existing_secret_restarts_its_workloads_once(
    cluster: FakeCluster, stub_keyring: FakeKeyring
) -> None:
    cluster.add_secret("llm", "qdrant-api-key", {"legacy": "kept-by-another-manager"})
    cluster.workloads = {("llm", "statefulset/qdrant"), ("llm", "statefulset/open-webui")}
    result = _push("--only", "llm/qdrant-api-key")
    assert (result.exit_code, cluster.commands("kubectl", "rollout")) == (
        0,
        [
            ["kubectl", "rollout", "restart", "statefulset/qdrant", "-n", "llm"],
            [
                "kubectl",
                "rollout",
                "status",
                "statefulset/qdrant",
                "-n",
                "llm",
                "--timeout=180s",
            ],
            ["kubectl", "rollout", "restart", "statefulset/open-webui", "-n", "llm"],
            [
                "kubectl",
                "rollout",
                "status",
                "statefulset/open-webui",
                "-n",
                "llm",
                "--timeout=180s",
            ],
        ],
    )


def test_a_missing_keyring_value_is_adopted_from_the_live_secret(
    cluster: FakeCluster, monkeypatch: pytest.MonkeyPatch, keyring_store: FakeKeyring
) -> None:
    backend = _install(monkeypatch, cluster, keyring_store, values={})
    cluster.add_secret("llm", "qdrant-api-key", {"api-key": "live-qdrant-value-0001"})
    result = _push("--only", "llm/qdrant-api-key")
    assert (
        result.exit_code,
        backend.writes,
        cluster.live_data("llm", "qdrant-api-key"),
        "api-key (keyring qdrant_api_key) adopted" in result.output,
        cluster.commands("kubectl", "rollout"),
    ) == (
        0,
        {
            "qdrant_api_key": "live-qdrant-value-0001",
            "qdrant_read_only_api_key": backend.writes["qdrant_read_only_api_key"],
        },
        {
            "api-key": "live-qdrant-value-0001",
            "read-only-api-key": backend.writes["qdrant_read_only_api_key"],
        },
        True,
        [],
    )


def test_the_token_keys_of_the_mcp_server_never_adopt_a_live_value(
    cluster: FakeCluster, monkeypatch: pytest.MonkeyPatch, keyring_store: FakeKeyring
) -> None:
    """A push older than #9750 wrote the admin tokens `argocd.token` and `grafana.token` to the
    token keys of Secret devops/mcp-server. With empty keyring entries for the MCP tokens, the
    push stores nothing and applies the live values unchanged. A key left out of the apply would
    lose its value to server-side apply, so the pod would restart with no token (#9778)."""
    backend = _install(monkeypatch, cluster, keyring_store, values={"mcp_token": MCP_TOKEN})
    live = {
        "DEVOPS_CLI_MCP_TOKEN": MCP_TOKEN,
        "DEVOPS_CLI_ARGOCD_TOKEN": "argocd-admin-session-0001",
        "DEVOPS_CLI_GRAFANA_TOKEN": "glsa_admin_0001",
    }
    cluster.add_secret("devops", "mcp-server", live, manager="devops-cli")
    cluster.workloads = {("devops", "deployment/mcp-server")}

    result = _push("--only", "devops/mcp-server")

    assert (
        result.exit_code,
        backend.writes,
        [
            {key: base64.b64decode(value).decode() for key, value in item["data"].items()}
            for item in cluster.applied_items()
        ],
        cluster.commands("kubectl", "rollout", "restart"),
        "DEVOPS_CLI_ARGOCD_TOKEN (keyring argocd_mcp_token) kept" in result.output,
    ) == (0, {}, [live], [], True)


_ARGOCD_KEPT = (
    "devops/mcp-server DEVOPS_CLI_ARGOCD_TOKEN: keyring argocd_mcp_token is empty, so the push "
    "keeps the live value and stores no copy; store it with `devops config set "
    "argocd.mcp_token`"
)


@pytest.mark.parametrize(
    ("live", "manager", "state", "warning"),
    [
        pytest.param(
            {"DEVOPS_CLI_MCP_TOKEN": MCP_TOKEN},
            "devops-cli",
            "would skip",
            "devops/mcp-server DEVOPS_CLI_ARGOCD_TOKEN: keyring argocd_mcp_token is empty; "
            "store it with `devops config set argocd.mcp_token`",
            id="no-live-value",
        ),
        pytest.param(
            {"DEVOPS_CLI_MCP_TOKEN": MCP_TOKEN, "DEVOPS_CLI_ARGOCD_TOKEN": "argocd-live-0001"},
            "kubectl-client-side-apply",
            "would keep",
            _ARGOCD_KEPT,
            id="value-of-another-manager",
        ),
        pytest.param(
            {"DEVOPS_CLI_MCP_TOKEN": MCP_TOKEN, "DEVOPS_CLI_ARGOCD_TOKEN": "argocd-live-0001"},
            "devops-cli",
            "would keep",
            _ARGOCD_KEPT,
            id="value-of-the-push",
        ),
        pytest.param(
            {"DEVOPS_CLI_MCP_TOKEN": MCP_TOKEN, "DEVOPS_CLI_ARGOCD_TOKEN": ""},
            "devops-cli",
            "would keep",
            _ARGOCD_KEPT,
            id="empty-value-of-the-push",
        ),
    ],
)
def test_the_plan_of_a_token_key_tells_what_the_push_does_to_the_live_value(
    cluster: FakeCluster,
    monkeypatch: pytest.MonkeyPatch,
    keyring_store: FakeKeyring,
    live: dict[str, str],
    manager: str,
    state: str,
    warning: str,
) -> None:
    """A token key with no keyring value keeps a live value, whatever field manager wrote it, so
    the plan restarts no pod (#9778, #9827)."""
    _install(monkeypatch, cluster, keyring_store, values={"mcp_token": MCP_TOKEN})
    cluster.add_secret("devops", "mcp-server", live, manager=manager)
    cluster.workloads = {("devops", "deployment/mcp-server")}

    result = _push("--only", "devops/mcp-server", "--plan")

    output = " ".join(result.output.split())
    assert (
        result.exit_code,
        f"DEVOPS_CLI_ARGOCD_TOKEN (keyring argocd_mcp_token) {state}," in output,
        warning in output,
        "would restart: none" in output,
    ) == (0, True, True, True)


def test_a_kept_live_value_that_is_not_utf8_is_applied_unchanged(
    cluster: FakeCluster, monkeypatch: pytest.MonkeyPatch, keyring_store: FakeKeyring
) -> None:
    """A kept value goes back to the cluster byte for byte, so its pod does not restart."""
    _install(monkeypatch, cluster, keyring_store, values={"mcp_token": MCP_TOKEN})
    cluster.add_secret(
        "devops",
        "mcp-server",
        {"DEVOPS_CLI_MCP_TOKEN": MCP_TOKEN, "DEVOPS_CLI_ARGOCD_TOKEN": "placeholder"},
        manager="devops-cli",
    )
    _set_raw(cluster, "devops", "mcp-server", "DEVOPS_CLI_ARGOCD_TOKEN", b"\xffargocd\xfe")
    cluster.workloads = {("devops", "deployment/mcp-server")}

    result = _push("--only", "devops/mcp-server")

    assert (
        result.exit_code,
        [item["data"]["DEVOPS_CLI_ARGOCD_TOKEN"] for item in cluster.applied_items()],
        cluster.commands("kubectl", "rollout", "restart"),
    ) == (0, [base64.b64encode(b"\xffargocd\xfe").decode()], [])


def test_a_live_key_that_no_row_writes_restarts_the_workloads(
    cluster: FakeCluster, monkeypatch: pytest.MonkeyPatch, keyring_store: FakeKeyring
) -> None:
    """Server-side apply removes a live key that the push owns alone and no longer writes, such
    as the key of a removed row. The push reads the owners with `--show-managed-fields`, so it
    sees the change, names the removed key in both plan and push output, and restarts the
    workloads (#9827, #9836)."""
    _install(monkeypatch, cluster, keyring_store, values={"mcp_token": MCP_TOKEN})
    cluster.add_secret(
        "devops",
        "mcp-server",
        {"DEVOPS_CLI_MCP_TOKEN": MCP_TOKEN, "DEVOPS_CLI_RETIRED_KEY": "retired-value-0001"},
        manager="devops-cli",
    )
    cluster.workloads = {("devops", "deployment/mcp-server")}

    plan_result = _push("--only", "devops/mcp-server", "--plan")
    plan_output = " ".join(plan_result.output.split())
    assert (
        plan_result.exit_code,
        "DEVOPS_CLI_RETIRED_KEY (no row) would remove" in plan_output,
        "would restart: deployment/mcp-server" in plan_output,
        "retired-value-0001" in plan_output,
    ) == (0, True, True, False)

    result = _push("--only", "devops/mcp-server")
    push_output = " ".join(result.output.split())

    assert (
        result.exit_code,
        "DEVOPS_CLI_RETIRED_KEY (no row) removed" in push_output,
        "retired-value-0001" in push_output,
        cluster.commands("kubectl", "rollout", "restart"),
    ) == (
        0,
        True,
        False,
        [["kubectl", "rollout", "restart", "deployment/mcp-server", "-n", "devops"]],
    )


def test_the_plan_of_brain_mcp_names_three_keys_and_the_old_embedding_key_as_removed(
    cluster: FakeCluster, monkeypatch: pytest.MonkeyPatch, keyring_store: FakeKeyring
) -> None:
    """The endpoint reads its embedding key from the minted Secret `brain-mcp-llm-key` (#11850).
    The push writes three keys. A key that an earlier push stored in `devops/brain-mcp` leaves
    the Secret, and the plan and the push both say so and print no value."""
    values = {**FULL_KEYRING, "valkey_roadmap_brainmcp": "example-brainmcp-password-0001"}
    _install(monkeypatch, cluster, keyring_store, values=values)
    first = _push("--only", "devops/brain-mcp", "--plan")
    cluster.add_secret(
        "devops",
        "brain-mcp",
        {"DEVOPS_CLI_AI_API_KEY": "sk-example-old-key"},
        manager="devops-cli",
    )
    second = _push("--only", "devops/brain-mcp", "--plan")
    push = _push("--only", "devops/brain-mcp")

    assert (first.exit_code, second.exit_code, push.exit_code) == (0, 0, 0)
    assert sorted(set(re.findall(r"DEVOPS_CLI_\w+", first.output))) == [
        "DEVOPS_CLI_QDRANT_API_KEY",
        "DEVOPS_CLI_ROADMAP_BRAIN_TOKEN",
        "DEVOPS_CLI_ROADMAP_STATE_PASSWORD",
    ]
    assert "DEVOPS_CLI_AI_API_KEY (no row) would remove" in " ".join(second.output.split())
    assert "DEVOPS_CLI_AI_API_KEY (no row) removed" in " ".join(push.output.split())
    assert "sk-example-old-key" not in first.output + second.output + push.output


def test_a_live_key_that_another_manager_also_owns_is_not_removed(
    cluster: FakeCluster, monkeypatch: pytest.MonkeyPatch, keyring_store: FakeKeyring
) -> None:
    """Server-side apply keeps a live key that no row writes while another field manager also
    owns it. So neither the plan nor the push lists the key as removed, and no workload
    restarts (#9857)."""
    _install(monkeypatch, cluster, keyring_store, values={"mcp_token": MCP_TOKEN})
    cluster.add_secret(
        "devops",
        "mcp-server",
        {"DEVOPS_CLI_MCP_TOKEN": MCP_TOKEN, "DEVOPS_CLI_RETIRED_KEY": "retired-value-0001"},
        manager="devops-cli",
    )
    cluster.secrets[("devops", "mcp-server")]["metadata"]["managedFields"].append(
        {"manager": "kubectl-edit", "fieldsV1": {"f:data": {"f:DEVOPS_CLI_RETIRED_KEY": {}}}}
    )
    cluster.workloads = {("devops", "deployment/mcp-server")}

    plan_output = " ".join(_push("--only", "devops/mcp-server", "--plan").output.split())
    result = _push("--only", "devops/mcp-server")

    assert (
        "would remove" in plan_output,
        "would restart: none" in plan_output,
        result.exit_code,
        cluster.commands("kubectl", "rollout", "restart"),
    ) == (False, True, 0, [])


def test_a_foreign_live_key_with_no_row_is_not_listed_as_removed(
    cluster: FakeCluster, monkeypatch: pytest.MonkeyPatch, keyring_store: FakeKeyring
) -> None:
    """A live key owned by another field manager is left alone by server-side apply, so neither
    plan nor push lists it as removed or restarts workloads (#9836)."""
    _install(monkeypatch, cluster, keyring_store, values={"mcp_token": MCP_TOKEN})
    cluster.add_secret(
        "devops",
        "mcp-server",
        {"DEVOPS_CLI_MCP_TOKEN": MCP_TOKEN, "ESO_OWNED_KEY": "eso-value-0001"},
        manager="external-secrets",
    )
    cluster.workloads = {("devops", "deployment/mcp-server")}

    plan_result = _push("--only", "devops/mcp-server", "--plan")
    plan_output = " ".join(plan_result.output.split())

    assert (
        plan_result.exit_code,
        "ESO_OWNED_KEY" in plan_output,
        "would remove" in plan_output,
        "would restart: none" in plan_output,
    ) == (0, False, False, True)


def test_a_differing_token_key_gets_advice_for_a_key_that_never_adopts(
    cluster: FakeCluster, monkeypatch: pytest.MonkeyPatch, keyring_store: FakeKeyring
) -> None:
    """A delete of the keyring entry of a key that never adopts keeps the live value and stores
    no copy, so the stop does not offer to adopt it. The replace names each Secret of such keys
    once, and a plan comes first, because a replace also rotates the other differing keys of
    those Secrets (#9778, #9857)."""
    backend = _install(
        monkeypatch,
        cluster,
        keyring_store,
        values={
            "mcp_token": MCP_TOKEN,
            "argocd_mcp_token": "argocd-keyring-0001",
            "grafana_mcp_token": "grafana-keyring-0001",
            "qdrant_api_key": QDRANT_KEY,
            "qdrant_read_only_api_key": QDRANT_READ_ONLY_KEY,
        },
    )
    cluster.add_secret(
        "llm",
        "qdrant-api-key",
        {"api-key": "qdrant-live-other-0001", "read-only-api-key": QDRANT_READ_ONLY_KEY},
    )
    cluster.add_secret(
        "devops",
        "mcp-server",
        {
            "DEVOPS_CLI_MCP_TOKEN": "mcp-live-other-0001",
            "DEVOPS_CLI_ARGOCD_TOKEN": "argocd-live-other-0001",
            "DEVOPS_CLI_GRAFANA_TOKEN": "grafana-live-other-0001",
        },
        manager="devops-cli",
    )

    result = _push("--only", "devops/mcp-server", "--only", "llm/qdrant-api-key")

    output = " ".join(result.output.split())
    assert (
        result.exit_code,
        "Live values differ from the keyring: llm/qdrant-api-key api-key, devops/mcp-server "
        "DEVOPS_CLI_MCP_TOKEN. Rerun "
        "with --rotate to replace them with the keyring's, or delete the keyring entry to adopt "
        "the live value." in output,
        "Live values differ from the keyring, and the push never adopts them: devops/mcp-server "
        "DEVOPS_CLI_ARGOCD_TOKEN, devops/mcp-server DEVOPS_CLI_GRAFANA_TOKEN. When the keyring "
        "values work, first run `devops k8s push-secrets --only devops/mcp-server --context "
        "test-ctx --rotate --plan`. The plan shows each key that a replace changes, and other "
        "keys of these Secrets can rotate too. If the plan is correct, run the command again "
        "without `--plan`. Otherwise, delete their keyring entries: the push then keeps the live "
        "values and stores no copy." in output,
        backend.writes,
        cluster.applies(),
    ) == (1, True, True, {}, [])


def test_a_generated_value_is_stored_in_the_keyring_before_the_apply(
    cluster: FakeCluster, monkeypatch: pytest.MonkeyPatch, keyring_store: FakeKeyring
) -> None:
    backend = _install(monkeypatch, cluster, keyring_store, values={})
    cluster.namespaces = {"llm", "cloudflared"}
    result = _push("--stack", "llm")
    write_at = cluster.events.index(f"keyring-write {LLM_GATEWAY_MASTER_KEY}")
    apply_at = cluster.events.index("kubectl apply --server-side")
    assert (
        result.exit_code,
        write_at < apply_at,
        backend.writes[LLM_GATEWAY_MASTER_KEY].startswith("sk-"),
        cluster.live_data("llm", "llm-gateway-secrets")["master-key"],
        sorted(backend.writes),
    ) == (
        0,
        True,
        True,
        backend.writes[LLM_GATEWAY_MASTER_KEY],
        [
            LLM_GATEWAY_MASTER_KEY,
            "qdrant_api_key",
            "qdrant_read_only_api_key",
            DEVOPS_CACHE_VALKEY_AGENT_KEY,
            DEVOPS_CACHE_VALKEY_BRAIN_KEY,
            DEVOPS_CACHE_VALKEY_METRICS_KEY,
            DEVOPS_CACHE_VALKEY_AUTH_KEY,
            DEVOPS_CACHE_VALKEY_SWEEP_KEY,
            "valkey_password",
        ],
    )


def test_the_devops_secret_does_not_adopt_the_gateway_master_key(
    cluster: FakeCluster, monkeypatch: pytest.MonkeyPatch, keyring_store: FakeKeyring
) -> None:
    backend = _install(
        monkeypatch,
        cluster,
        keyring_store,
        values={
            "service_github_app_private_key": APP_KEY,
            "searxng_secret_key": SEARXNG_SECRET,
            "searxng_metrics_password": SEARXNG_METRICS_PASSWORD,
            "mcp_token": MCP_TOKEN,
            "qdrant_api_key": "qdrant-keyring-value-0001",
        },
    )
    cluster.add_secret("llm", "llm-gateway-secrets", {"master-key": "sk-live-gateway-0001"})
    sweep_val, brain_val, agent_val = ("sweep-role-1", "brain-role-1", "agent-role-1")
    cluster.add_secret(
        "llm",
        "valkey-devops-auth",
        {
            "password": "live-devops-cache-0001",
            "sweep": sweep_val,
            "brain": brain_val,
            "agent": agent_val,
        },
    )
    result = _push("--stack", "devops")
    assert (result.exit_code, backend.writes, cluster.live_data("devops", "devops-cli")) == (
        0,
        {
            DEVOPS_CACHE_VALKEY_AUTH_KEY: "live-devops-cache-0001",
            DEVOPS_CACHE_VALKEY_SWEEP_KEY: sweep_val,
            DEVOPS_CACHE_VALKEY_BRAIN_KEY: brain_val,
            DEVOPS_CACHE_VALKEY_AGENT_KEY: agent_val,
            "qdrant_read_only_api_key": backend.writes["qdrant_read_only_api_key"],
            # The push generates the token of the brain endpoint (#9693).
            "roadmap_brain_token": backend.writes["roadmap_brain_token"],
            # The push generates the passwords of the users of valkey-roadmap (#7294).
            **{key: backend.writes[key] for key in VALKEY_ROADMAP_KEYS},
            # And the named bearer tokens for the roadmap Service API (#4586).
            **{key: backend.writes[key] for key in ROADMAP_API_KEYS},
        },
        {
            APP_KEY_ENTRY: APP_KEY,
            "DEVOPS_CLI_MCP_IMPLEMENT_TOKEN": MCP_TOKEN,
            "DEVOPS_CLI_MCP_STAGE_TOKEN": MCP_TOKEN,
            "DEVOPS_CLI_VALKEY_PASSWORD": "live-devops-cache-0001",
            "VALKEY_SWEEP_PASSWORD": sweep_val,
            "VALKEY_BRAIN_PASSWORD": brain_val,
            "VALKEY_AGENT_PASSWORD": agent_val,
            "DEVOPS_CLI_QDRANT_API_KEY": backend.writes["qdrant_read_only_api_key"],
            "ROADMAP_API_TOKEN_GRAFANA": backend.writes[ROADMAP_API_GRAFANA_AUTH_KEY],
            "ROADMAP_API_TOKEN_STARTPAGE": backend.writes[ROADMAP_API_STARTPAGE_AUTH_KEY],
            "ROADMAP_API_TOKEN_CLI": backend.writes[ROADMAP_API_CLI_AUTH_KEY],
            "DEVOPS_CLI_SERVICE_API_TOKENS": (
                f'{{"grafana":"{backend.writes[ROADMAP_API_GRAFANA_AUTH_KEY]}",'
                f'"startpage":"{backend.writes[ROADMAP_API_STARTPAGE_AUTH_KEY]}",'
                f'"cli":"{backend.writes[ROADMAP_API_CLI_AUTH_KEY]}"}}'
            ),
        },
    )


def test_a_gateway_key_without_the_litellm_prefix_fails(
    cluster: FakeCluster, monkeypatch: pytest.MonkeyPatch, keyring_store: FakeKeyring
) -> None:
    _install(
        monkeypatch,
        cluster,
        keyring_store,
        values={LLM_GATEWAY_MASTER_KEY: "no-prefix-value-0001"},
    )
    result = _push("--only", "llm/llm-gateway-secrets")
    assert (
        result.exit_code,
        "llm_gateway_master_key does not start with `sk-`" in result.output,
    ) == (
        1,
        True,
    )
    assert cluster.applies() == []


def test_a_differing_live_value_stops_the_push_without_rotate(
    cluster: FakeCluster, stub_keyring: FakeKeyring
) -> None:
    cluster.add_secret("llm", "qdrant-api-key", {"api-key": "live-other-value-0001"})
    result = _push("--only", "llm/qdrant-api-key")
    message = (
        "Live values differ from the keyring: llm/qdrant-api-key api-key. Rerun with --rotate "
        "to replace them with the keyring's, or delete the keyring entry to adopt the live value."
    )
    assert (
        result.exit_code,
        message in " ".join(result.output.split()),
        stub_keyring.writes,
        cluster.applies(),
    ) == (1, True, {}, [])


def test_rotate_applies_the_keyring_value_and_restarts_each_workload_once(
    cluster: FakeCluster, stub_keyring: FakeKeyring
) -> None:
    cluster.add_secret("llm", "llm-gateway-secrets", {"master-key": "sk-live-other-0001"})
    cluster.workloads = {("llm", "deployment/llm-gateway")}
    result = _push("--only", "llm/llm-gateway-secrets", "--rotate")
    assert (
        result.exit_code,
        cluster.live_data("llm", "llm-gateway-secrets"),
        cluster.commands("kubectl", "rollout"),
        "Open WebUI keeps the gateway connection" in result.output,
    ) == (
        0,
        {"master-key": GATEWAY_KEY},
        [
            ["kubectl", "rollout", "restart", "deployment/llm-gateway", "-n", "llm"],
            [
                "kubectl",
                "rollout",
                "status",
                "deployment/llm-gateway",
                "-n",
                "llm",
                "--timeout=180s",
            ],
        ],
        True,
    )


def test_no_restart_prints_the_commands_and_runs_none(
    cluster: FakeCluster, stub_keyring: FakeKeyring
) -> None:
    cluster.add_secret("llm", "llm-gateway-secrets", {"master-key": "sk-live-other-0001"})
    cluster.workloads = {("llm", "deployment/llm-gateway")}
    result = _push("--only", "llm/llm-gateway-secrets", "--rotate", "--no-restart")
    assert (
        result.exit_code,
        cluster.commands("kubectl", "rollout"),
        "kubectl rollout restart deployment/llm-gateway -n llm --context test-ctx" in result.output,
    ) == (0, [], True)


def test_a_rollout_status_that_fails_raises_a_write_error_that_names_the_workload(
    cluster: FakeCluster, stub_keyring: FakeKeyring
) -> None:
    """A restarted workload that does not finish its rollout fails the push, so no run reports
    success while the new pod does not start (#9210)."""
    cluster.workloads = {("llm", "deployment/valkey-devops")}
    cluster.fail_rollout_status = True
    selected, _ = secrets_by_ref(["llm/valkey-devops-auth"])
    options = PushOptions(context="test-ctx", strict_namespaces=True)

    with pytest.raises(ClusterSecretWriteError) as raised:
        execute_push(plan_push(selected, options), options)

    done = "; ".join(raised.value.completed)
    assert (
        "deployment/valkey-devops" in str(raised.value),
        "Secrets applied: llm/valkey-devops-auth" in done,
        "llm/valkey-devops-auth workloads restarted: deployment/valkey-devops" in done,
    ) == (True, True, True)


def test_a_rollout_status_that_passes_waits_with_the_timeout_of_the_constant(
    cluster: FakeCluster, stub_keyring: FakeKeyring
) -> None:
    """The push waits for each workload it restarts, with `--timeout` from
    `DEFAULT_K8S_ROLLOUT_TIMEOUT_SECONDS`."""
    cluster.workloads = {("llm", "deployment/valkey-devops")}
    result = _push("--only", "llm/valkey-devops-auth")
    assert (result.exit_code, cluster.commands("kubectl", "rollout")) == (
        0,
        [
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
        ],
    ), result.output


def test_a_plan_and_a_no_restart_push_run_no_rollout_status(
    cluster: FakeCluster, stub_keyring: FakeKeyring
) -> None:
    """A plan restarts nothing, and `--no-restart` prints the commands instead, so neither runs a
    wait."""
    cluster.workloads = {("llm", "deployment/valkey-devops")}
    planned = _push("--only", "llm/valkey-devops-auth", "--plan")
    no_restart = _push("--only", "llm/valkey-devops-auth", "--no-restart")
    assert (
        planned.exit_code,
        no_restart.exit_code,
        cluster.commands("kubectl", "rollout"),
    ) == (0, 0, []), f"{planned.output}{no_restart.output}"


def test_a_push_for_stacks_run_restarts_with_no_rollout_status(
    cluster: FakeCluster, stub_keyring: FakeKeyring
) -> None:
    """`deploy-stack` pushes before its Helm and manifest steps, so its push restarts the
    workloads and returns without a wait."""
    cluster.workloads = {("llm", "deployment/valkey-devops")}
    cluster.fail_rollout_status = True
    push_for_stacks(["llm"], "test-ctx", CLUSTER_SECRETS)
    assert cluster.commands("kubectl", "rollout") == [
        ["kubectl", "rollout", "restart", "deployment/valkey-devops", "-n", "llm"]
    ]


def test_a_push_for_stacks_run_passes_when_a_rollout_status_fails(
    cluster: FakeCluster, stub_keyring: FakeKeyring
) -> None:
    """A rollout that a `deploy-stack` push cannot wait for shows in its later steps or in the
    next `push-secrets` run, not in the push."""
    cluster.workloads = {("llm", "deployment/valkey-devops")}
    cluster.fail_rollout_status = True

    push_for_stacks(["llm"], "test-ctx", CLUSTER_SECRETS)

    assert cluster.live_data("llm", "valkey-devops-auth")["password"] == DEVOPS_CACHE_PASSWORD


def test_missing_required_sources_are_named_together_and_nothing_is_written(
    cluster: FakeCluster, monkeypatch: pytest.MonkeyPatch, keyring_store: FakeKeyring
) -> None:
    backend = _install(monkeypatch, cluster, keyring_store, values={})
    result = _push("--stack", "devops")
    output = " ".join(result.output.split())
    assert (
        result.exit_code,
        "keyring service_github_app_private_key is empty" in output,
        "devops config set service.github_app.private_key" in output,
        backend.writes,
        cluster.applies(),
    ) == (1, True, True, {}, [])


def test_a_missing_optional_source_is_skipped_with_a_warning_and_left_out(
    cluster: FakeCluster, monkeypatch: pytest.MonkeyPatch, keyring_store: FakeKeyring
) -> None:
    values = {k: v for k, v in FULL_KEYRING.items() if k != "cloudflare_tunnel_token"}
    _install(monkeypatch, cluster, keyring_store, values=values)
    result = _push("--stack", "base")
    output = " ".join(result.output.split())
    assert (
        result.exit_code,
        "devops config set cloudflare.tunnel_token" in output,
        cluster.applies(),
    ) == (0, True, [])


def test_a_locked_keyring_stops_before_any_kubectl(
    cluster: FakeCluster, monkeypatch: pytest.MonkeyPatch, keyring_store: FakeKeyring
) -> None:
    backend = _install(monkeypatch, cluster, keyring_store, locked=True)
    result = _push()
    assert (result.exit_code, "devops devcontainer unlock-keyring" in result.output) == (1, True)
    assert (cluster.calls, backend.writes) == ([], {})


def test_no_keyring_backend_stops_before_any_kubectl(
    cluster: FakeCluster, keyring_store: FakeKeyring
) -> None:
    keyring_store.selected = FailKeyring()
    result = _push()
    assert (
        result.exit_code,
        "no encrypted OS keyring backend" in result.output,
        "keyring.backends.fail.Keyring" in " ".join(result.output.split()),
        cluster.calls,
    ) == (1, True, True, [])


def test_headless_auth_stops_before_any_kubectl(
    cluster: FakeCluster, stub_keyring: FakeKeyring, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DEVOPS_CLI_HEADLESS_AUTH", "true")
    result = _push()
    assert (result.exit_code, "DEVOPS_CLI_HEADLESS_AUTH" in result.output, cluster.calls) == (
        1,
        True,
        [],
    )
    assert (stub_keyring.reads, stub_keyring.writes) == ([], {})


def test_only_applies_one_secret_and_reads_only_its_source(
    cluster: FakeCluster, stub_keyring: FakeKeyring
) -> None:
    result = _push("--only", "llm/qdrant-api-key")
    assert (
        result.exit_code,
        [f"{i['metadata']['namespace']}/{i['metadata']['name']}" for i in cluster.applied_items()],
        stub_keyring.secret_reads(),
    ) == (0, ["llm/qdrant-api-key"], {"qdrant_api_key", "qdrant_read_only_api_key"})


def test_an_unknown_only_name_exits_2_listing_the_table(
    cluster: FakeCluster, stub_keyring: FakeKeyring, cli: Callable[..., Any]
) -> None:
    result = cli("k8s", "push-secrets", "--context", "test-ctx", "--only", "llm/nope")
    assert (result.exit_code, "llm/qdrant-api-key" in result.output, cluster.calls) == (2, True, [])


def test_an_unknown_stack_exits_2(
    cluster: FakeCluster, stub_keyring: FakeKeyring, cli: Callable[..., Any]
) -> None:
    assert cli("k8s", "push-secrets", "--context", "test-ctx", "--stack", "nope").exit_code == 2


_PUSH_SPANS = ("cli.push-secrets", "cli.k8s")


@pytest.mark.parametrize(
    ("args", "values", "error", "exit_code", "line", "message"),
    [
        (
            ["--stack", "devops"],
            {},
            "ClusterSecretPushError",
            1,
            "Cluster Secrets not pushed; nothing was written.",
            "Missing or invalid sources:",
        ),
        (
            ["--only", "llm/nope"],
            None,
            "ValidationError",
            2,
            "Unknown Secret: llm/nope.",
            "Unknown Secret: llm/nope.",
        ),
        (
            ["--stack", "nope"],
            None,
            "ValidationError",
            2,
            "Unknown stack 'nope'.",
            "Unknown stack 'nope'.",
        ),
    ],
    ids=["plan-reports-a-problem", "unknown-only-name", "unknown-stack"],
)
def test_the_span_of_each_push_refusal_names_the_error(
    args: list[str],
    values: dict[str, str] | None,
    error: str,
    exit_code: int,
    line: str,
    message: str,
    cli: Callable[..., Any],
    cluster: FakeCluster,
    keyring_store: FakeKeyring,
    monkeypatch: pytest.MonkeyPatch,
    otlp: FakeCollector,
) -> None:
    """A refusal that the command printed and exited with no cause gave the spans of the command
    and of its group the `error.type` `_OTHER` and no `error.message` (#9474). The command raises
    the error, and the exit seam records its class and its masked message."""
    _install(monkeypatch, cluster, keyring_store, values=FULL_KEYRING if values is None else values)

    result = cli("k8s", "push-secrets", "--context", "test-ctx", *args)

    spans = {span.name: span.attributes for span in otlp.spans}
    assert (result.exit_code, line in " ".join(result.output.split())) == (exit_code, True)
    assert [(name, spans[name].get("error.type")) for name in _PUSH_SPANS] == [
        (name, error) for name in _PUSH_SPANS
    ]
    assert message in spans["cli.push-secrets"].get("error.message", "")


def test_stack_devops_reads_the_app_key_and_webhook_secret_and_runs_no_gh(
    cluster: FakeCluster, stub_keyring: FakeKeyring
) -> None:
    result = _push("--stack", "devops")
    assert (
        result.exit_code,
        stub_keyring.secret_reads(),
        cluster.commands("gh"),
        cluster.live_data("devops", "devops-cli")[APP_KEY_ENTRY],
    ) == (
        0,
        {
            "service_github_app_private_key",
            "service_github_app_webhook_secret",
            "firecrawl_api_key",
            DEVOPS_CACHE_VALKEY_AUTH_KEY,
            DEVOPS_CACHE_VALKEY_SWEEP_KEY,
            DEVOPS_CACHE_VALKEY_BRAIN_KEY,
            DEVOPS_CACHE_VALKEY_AGENT_KEY,
            "mcp_token",
            "argocd_mcp_token",
            "grafana_mcp_token",
            "infra_ssh_private_key",
            "openrouter_management_key",
            "gitea_gate_token",
            "renovate_github_app_private_key",
            "qdrant_api_key",
            "qdrant_read_only_api_key",
            "roadmap_brain_token",
            *VALKEY_ROADMAP_KEYS,
            *ROADMAP_API_KEYS,
        },
        [],
        APP_KEY,
    )


def test_a_missing_namespace_skips_under_stack_and_fails_under_only(
    cluster: FakeCluster, stub_keyring: FakeKeyring
) -> None:
    cluster.namespaces = {"llm", "devops"}
    skipped = _push("--stack", "base")
    failed = _push("--only", "cloudflared/cloudflared-token")
    assert (
        skipped.exit_code,
        "Namespace cloudflared not found" in skipped.output,
        failed.exit_code,
        cluster.applies(),
    ) == (0, True, 1, [])


def test_gitea_repo_creds_secret_row_and_namespace_gate(
    cluster: FakeCluster, stub_keyring: FakeKeyring
) -> None:
    """argocd/gitea-repo-creds is gated by namespace gitea and skips on minikube (#1082)."""
    secret = next(s for s in load_cluster_secrets_table() if s.ref == "argocd/gitea-repo-creds")
    assert secret.gate_namespace == "gitea"
    assert secret.labels.get("argocd.argoproj.io/secret-type") == "repo-creds"
    entries = {e.key: e.source for e in secret.entries}
    assert (
        getattr(entries["url"], "value", None) == "http://gitea-http.gitea.svc.cluster.local:3000/"
    )
    assert getattr(entries["type"], "value", None) == "git"

    # Gitea namespace absent: skipped under --stack gitea
    cluster.namespaces = {"argocd"}
    skipped = _push("--stack", "gitea")
    assert skipped.exit_code == 0
    assert "Namespace gitea not found" in skipped.output
    assert not any(s.ref == "argocd/gitea-repo-creds" for s in cluster.applies())


def test_the_leaked_last_applied_annotation_is_removed_once(
    cluster: FakeCluster, stub_keyring: FakeKeyring
) -> None:
    leaked = {"kubectl.kubernetes.io/last-applied-configuration": "{}"}
    cluster.add_secret("llm", "qdrant-api-key", {"api-key": QDRANT_KEY}, annotations=leaked)
    cluster.add_secret("llm", "valkey-auth", {"VALKEY_PASSWORD": CACHE_PASSWORD})
    result = _push("--only", "llm/qdrant-api-key", "--only", "llm/valkey-auth")
    assert (result.exit_code, cluster.commands("kubectl", "annotate")) == (
        0,
        [
            [
                "kubectl",
                "annotate",
                "secret/qdrant-api-key",
                "-n",
                "llm",
                "kubectl.kubernetes.io/last-applied-configuration-",
            ]
        ],
    )


def test_no_value_reaches_argv_logs_or_output(
    cluster: FakeCluster,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    keyring_store: FakeKeyring,
) -> None:
    caplog.set_level(logging.DEBUG)
    backend = _install(
        monkeypatch,
        cluster,
        keyring_store,
        values={
            "cloudflare_tunnel_token": TUNNEL_TOKEN,
            "service_github_app_private_key": APP_KEY,
            "searxng_metrics_password": SEARXNG_METRICS_PASSWORD,
        },
    )
    cluster.add_secret("llm", "qdrant-api-key", {"api-key": "live-qdrant-value-0002"})
    result = _push()
    values = [
        TUNNEL_TOKEN,
        SEARXNG_METRICS_PASSWORD,
        "live-qdrant-value-0002",
        *backend.writes.values(),
    ]
    encoded = [base64.b64encode(v.encode()).decode() for v in values]
    argv = " ".join(" ".join(call.argv) for call in cluster.calls)
    texts = [argv, caplog.text, result.output, result.stderr if result.stderr_bytes else ""]
    assert (result.exit_code, [v for v in values + encoded if any(v in t for t in texts)]) == (
        0,
        [],
    )


def test_a_real_push_returns_the_same_type_with_its_plan(
    cluster: FakeCluster, stub_keyring: FakeKeyring
) -> None:
    result = run_push(CLUSTER_SECRETS[1:2], PushOptions(context="test-ctx"), mode=PushMode.PUSH)
    assert (type(result), result.dry_run, result.plan is not None) == (PushResult, False, True)


def test_under_only_every_request_after_the_namespace_reads_needs_them_all() -> None:
    from devops_cli.k8s.cluster_secrets import secrets_by_ref

    selected, _ = secrets_by_ref(["llm/qdrant-api-key", "devops/devops-cli"])
    requests = dry_run_push(selected, PushOptions(strict_namespaces=True)).requests
    assert [r.method for r in requests if not r.condition] == [
        "keyring read",
        "kubectl get",
        "kubectl get",
    ]


def test_a_failed_apply_echoes_no_kubectl_output_and_names_what_was_written(
    cluster: FakeCluster,
    monkeypatch: pytest.MonkeyPatch,
    process_fake: ProcessFake,
    keyring_store: FakeKeyring,
) -> None:
    backend = _install(monkeypatch, cluster, keyring_store, values={})
    cluster.namespaces = {"llm"}
    quoted: list[str] = []

    def failing_apply(call: ProcessCall) -> subprocess.CompletedProcess[str]:
        if call.argv[:3] == ("kubectl", "apply", "--server-side"):
            encoded = json.loads(call.stdin or "{}")["items"][0]["data"]["api-key"]
            quoted.append(encoded[3:38])
            return subprocess.CompletedProcess(
                list(call.argv), 1, "", f"error: invalid {quoted[0]}"
            )
        return cluster(call)

    process_fake.answer(lambda _call: True, ProcessAnswer(side_effect=failing_apply))
    result = _push("--only", "llm/qdrant-api-key")
    output = " ".join(result.output.split())
    assert (
        result.exit_code,
        quoted[0] in result.output,
        "nothing was written" in output,
        "keyring entries stored: qdrant_api_key, qdrant_read_only_api_key" in output,
        "llm/qdrant-api-key" in output,
        sorted(backend.writes),
    ) == (1, False, False, True, True, ["qdrant_api_key", "qdrant_read_only_api_key"])


def test_a_live_value_that_is_not_utf8_is_never_adopted(
    cluster: FakeCluster, monkeypatch: pytest.MonkeyPatch, keyring_store: FakeKeyring
) -> None:
    backend = _install(monkeypatch, cluster, keyring_store, values={})
    cluster.add_secret("llm", "qdrant-api-key", {"api-key": "placeholder"})
    _set_raw(cluster, "llm", "qdrant-api-key", "api-key", b"\xffqdrant\xfe")
    result = _push("--only", "llm/qdrant-api-key")
    output = " ".join(result.output.split())
    assert (
        result.exit_code,
        "live llm/qdrant-api-key api-key is not UTF-8" in output,
        backend.writes,
        cluster.applies(),
    ) == (1, True, {}, [])


def test_a_keyring_value_against_a_non_utf8_live_value_differs(
    cluster: FakeCluster, stub_keyring: FakeKeyring
) -> None:
    cluster.add_secret("llm", "qdrant-api-key", {"api-key": "placeholder"})
    _set_raw(cluster, "llm", "qdrant-api-key", "api-key", QDRANT_KEY.encode() + b"\xff")
    held = _push("--only", "llm/qdrant-api-key")
    rotated = _push("--only", "llm/qdrant-api-key", "--rotate")
    assert (held.exit_code, "--rotate" in held.output, rotated.exit_code) == (1, True, 0)
    assert cluster.live_data("llm", "qdrant-api-key") == {
        "api-key": QDRANT_KEY,
        "read-only-api-key": QDRANT_READ_ONLY_KEY,
    }


def test_an_adopted_value_without_the_prefix_names_the_live_secret(
    cluster: FakeCluster, monkeypatch: pytest.MonkeyPatch, keyring_store: FakeKeyring
) -> None:
    _install(monkeypatch, cluster, keyring_store, values={})
    cluster.add_secret("llm", "llm-gateway-secrets", {"master-key": "no-prefix-live-0001"})
    result = _push("--only", "llm/llm-gateway-secrets")
    output = " ".join(result.output.split())
    assert (
        result.exit_code,
        "live llm/llm-gateway-secrets master-key does not start with `sk-`" in output,
        "keyring llm_gateway_master_key does not start" in output,
    ) == (1, True, False)


def test_a_derived_connection_string_quotes_a_literal_user_and_a_generated_password(
    cluster: FakeCluster, monkeypatch: pytest.MonkeyPatch, keyring_store: FakeKeyring
) -> None:
    backend = _install(monkeypatch, cluster, keyring_store, values={})
    options = PushOptions(context="test-ctx")
    plan = plan_push([_db_row()], options)
    execute_push(plan, options)
    live = cluster.live_data("devops", "example-db")
    dsn = urlsplit(live["DSN"])
    assert (
        [(e.entry.key, e.state.value, e.store_key) for e in plan.secrets[0].entries],
        (unquote(dsn.username or ""), unquote(dsn.password or ""), dsn.hostname, dsn.port),
        (dsn.path, dsn.query),
        backend.writes,
    ) == (
        [
            ("username", "created", None),
            ("password", "generated", DB_KEY),
            ("DSN", "created", None),
        ],
        (DB_USER, live["password"], "db.example.com", 5432),
        ("/app", "sslmode=require"),
        {DB_KEY: live["password"]},
    )


def test_a_derived_entry_before_its_input_is_built_from_the_adopted_value(
    cluster: FakeCluster, monkeypatch: pytest.MonkeyPatch, keyring_store: FakeKeyring
) -> None:
    password = "p@ss:w/rd?#%"
    live_dsn = DSN_TEMPLATE.format(user=quote(DB_USER, safe=""), password=quote(password, safe=""))
    _install(monkeypatch, cluster, keyring_store, values={})
    cluster.add_secret(
        "devops",
        "example-db",
        {"username": DB_USER, "password": password, "DSN": live_dsn},
        manager="devops-cli",
    )
    plan = plan_push([_db_row(dsn_first=True)], PushOptions(context="test-ctx"))
    assert _entry_states(plan) == [
        ("DSN", "unchanged"),
        ("username", "unchanged"),
        ("password", "adopted"),
    ]


def test_a_derived_hook_url_is_skipped_until_its_managed_input_has_a_value(
    cluster: FakeCluster, monkeypatch: pytest.MonkeyPatch, keyring_store: FakeKeyring
) -> None:
    hook = KeyringSource.for_credential("firecrawl.api_key")
    row = _hook_row(hook, required=False)
    backend = _install(monkeypatch, cluster, keyring_store, values={})
    options = PushOptions(context="test-ctx")
    before = plan_push([row], options).secrets[0].entries[0]
    backend.values[hook.key] = "hook id 0001"
    after = plan_push([row], options).secrets[0].entries[0]
    assert ((before.state.value, before.problem), (after.state.value, after.value)) == (
        (
            "skipped",
            "devops/example-hook url: derived from keyring firecrawl_api_key, which has no "
            "value; store it with `devops config set firecrawl.api_key`",
        ),
        ("created", "http://mattermost.mattermost.svc.cluster.local:8065/hooks/hook%20id%200001"),
    )


def test_a_differing_derived_value_needs_rotate(
    cluster: FakeCluster, monkeypatch: pytest.MonkeyPatch, keyring_store: FakeKeyring
) -> None:
    _install(monkeypatch, cluster, keyring_store, values={DB_KEY: "db-value-0001"})
    cluster.add_secret(
        "devops",
        "example-db",
        {"username": DB_USER, "password": "db-value-0001", "DSN": "postgres://old.example.com"},
        manager="devops-cli",
    )
    states = [
        _entry_states(plan_push([_db_row()], PushOptions(context="test-ctx", rotate=rotate)))
        for rotate in (False, True)
    ]
    assert states == [
        [("username", "unchanged"), ("password", "unchanged"), ("DSN", "differs")],
        [("username", "unchanged"), ("password", "unchanged"), ("DSN", "rotated")],
    ]


def test_a_pushed_manifest_carries_the_secret_type_of_its_row(
    cluster: FakeCluster, monkeypatch: pytest.MonkeyPatch, keyring_store: FakeKeyring
) -> None:
    _install(
        monkeypatch,
        cluster,
        keyring_store,
        values={DB_KEY: "db-value-0001", "example_token": "t-0001"},
    )
    rows = [_db_row(), _token_row()]
    options = PushOptions(context="test-ctx")
    dry_run = dry_run_push(rows, options).requests
    shown = json.loads(next(r.stdin for r in dry_run if r.stdin) or "{}")["items"]
    execute_push(plan_push(rows, options), options)
    assert (
        {item["metadata"]["name"]: item["type"] for item in cluster.applied_items()},
        {item["metadata"]["name"]: item["type"] for item in shown},
    ) == (
        {"example-db": "kubernetes.io/basic-auth", "example-token": "Opaque"},
        {"example-db": "kubernetes.io/basic-auth", "example-token": "Opaque"},
    )


def test_push_secrets_with_fixture_environment_tree(
    tmp_path: Path, cluster: FakeCluster, stub_keyring: FakeKeyring
) -> None:
    """A fixture environment tree with cluster-secrets.toml gives the fixture rows and product rows."""
    from devops_cli.k8s.cluster_secrets import load_cluster_secrets
    from tests.support.paths import REPO_ROOT

    env_dir = tmp_path / "k8s"
    env_dir.mkdir(parents=True)
    fixture_src = REPO_ROOT / "tests" / "fixtures" / "cluster-secrets.toml"
    (env_dir / "cluster-secrets.toml").write_text(
        fixture_src.read_text(encoding="utf-8"), encoding="utf-8"
    )

    fixture_rows = load_cluster_secrets(env_dir / "cluster-secrets.toml")
    expected_refs = {s.ref for s in fixture_rows} | {s.ref for s in CLUSTER_SECRETS}

    result = _push("--plan", "--k8s-dir", str(env_dir))
    assert result.exit_code == 0
    for ref in expected_refs:
        assert ref in result.output


def test_store_hint_names_from_file_only_for_multiline_keyring_sources() -> None:
    """Multi-line keyring sources name --from-file <key-file>; single-line sources stay unchanged (#7435)."""
    multi = KeyringSource("infra_ssh_private_key", "infra.ssh_private_key", multi_line=True)
    single = KeyringSource("example_token", "example.token")
    assert (_store_hint(multi), _store_hint(single)) == (
        "; store it with `devops config set infra.ssh_private_key --from-file <key-file>`",
        "; store it with `devops config set example.token`",
    )


def test_cluster_secret_table_marks_private_key_sources_multiline() -> None:
    """Private-key KeyringSource rows are flagged multi-line across CLUSTER_SECRETS and cluster-secrets.toml (#7435)."""
    from devops_cli.k8s.cluster_secrets import load_cluster_secrets
    from tests.support.paths import REPO_ROOT

    rows = (
        *load_cluster_secrets(REPO_ROOT / "tests" / "fixtures" / "cluster-secrets.toml"),
        *CLUSTER_SECRETS,
    )
    by_option = {
        entry.source.option: entry.source.multi_line
        for row in rows
        for entry in row.entries
        if isinstance(entry.source, KeyringSource) and entry.source.option is not None
    }
    expected_multiline = (
        "service.github_app.private_key",
        "renovate.github_app_private_key",
        "argocd.github_app_private_key",
        "infra.ssh_private_key",
    )
    assert {opt: by_option[opt] for opt in expected_multiline} == dict.fromkeys(
        expected_multiline, True
    )
    assert by_option["firecrawl.api_key"] is False


def test_missing_private_key_plan_problem_names_from_file(
    cluster: FakeCluster, stub_keyring: FakeKeyring
) -> None:
    """When infra.ssh_private_key is absent everywhere, the plan message names --from-file <key-file> (#7435)."""
    (row,) = [s for s in CLUSTER_SECRETS if s.ref == INFRA_SSH_KEY]
    entry = plan_push([row], PushOptions(context="test-ctx")).secrets[0].entries[0]
    assert entry.problem == (
        "devops/infra-ssh-key id_ed25519: keyring infra_ssh_private_key is empty and "
        "devops/infra-ssh-key id_ed25519 holds no value; store it with "
        "`devops config set infra.ssh_private_key --from-file <key-file>`"
    )


def test_push_secrets_builds_qdrant_research_jwt_without_leaking_key(
    cluster: FakeCluster, stub_keyring: FakeKeyring
) -> None:
    """`devops k8s push-secrets` derives a Qdrant HS256 JWT with rw access on `devops_research`
    only, no `exp` claim, and no key or token value in command output (#4015)."""
    import warnings

    import jwt

    result = _push("--only", "devops/qdrant-research-token")

    assert result.exit_code == 0, result.output
    live = cluster.live_data("devops", "qdrant-research-token")
    token = live["api-key"]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", jwt.InsecureKeyLengthWarning)
        claims = jwt.decode(token, QDRANT_KEY, algorithms=["HS256"])
    assert claims == {"access": [{"collection": "devops_research", "access": "rw"}]}
    assert "exp" not in claims
    assert QDRANT_KEY not in result.output
    assert token not in result.output


def test_product_cluster_secrets_omits_eso_owned_roadmap_service_llm_key() -> None:
    """Product CLUSTER_SECRETS SHALL hold no row for ESO-owned devops/roadmap-service-llm-key (#9841)."""
    assert all(secret.ref != "devops/roadmap-service-llm-key" for secret in CLUSTER_SECRETS)


def test_push_secrets_plan_skips_eso_owned_roadmap_service_llm_key(
    cluster: FakeCluster, stub_keyring: FakeKeyring
) -> None:
    """`devops k8s push-secrets --plan` for devops does not stop on ESO-owned roadmap-service-llm-key (#9841)."""
    cluster.add_secret(
        "devops",
        "roadmap-service-llm-key",
        {"api-key": "sk-eso-live-different-value"},
        manager="externalsecrets.external-secrets.io/roadmap-service-llm-key",
    )

    result = _push("--stack", "devops", "--plan")

    assert result.exit_code == 0, result.output
    assert "devops/roadmap-service-llm-key" not in result.output
    assert "Live values differ from the keyring" not in result.output
