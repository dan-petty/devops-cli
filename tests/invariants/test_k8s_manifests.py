"""The table of cluster Secrets (`CLUSTER_SECRETS`): its keyring sources, the options that its
keys feed, the sync that reads none of its Secrets back, and the README that lists it (#1322).

The tests read the product rows of the source code and the environment rows of
`tests/fixtures/cluster-secrets.toml`: devops-cli ships no environment tree (#7290). The form of the manifests under `k8s/` is the work of
the `kubeconform` and `kube-linter` hooks, and no test asserts a value of them (#6060).
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from devops_cli.config.env import keyring_names, option_env_vars
from devops_cli.k8s.cluster_secrets import (
    CLUSTER_SECRETS,
    DEVOPS_CACHE_VALKEY_AGENT_KEY,
    DEVOPS_CACHE_VALKEY_AUTH_KEY,
    DEVOPS_CACHE_VALKEY_BRAIN_KEY,
    DEVOPS_CACHE_VALKEY_METRICS_KEY,
    DEVOPS_CACHE_VALKEY_SWEEP_KEY,
    GRAFANA_RENDERER_AUTH_KEY,
    GRAFANA_SECURITY_KEY,
    LLM_GATEWAY_MASTER_KEY,
    MATTERMOST_DB_AUTH_KEY,
    SEARXNG_METRICS_AUTH_KEY,
    SEARXNG_SERVER_KEY,
    keyring_only_keys,
    keyring_sources,
    load_cluster_secrets_table,
)
from tests.support.paths import FIXTURES

TABLE_REFS = {secret.ref for secret in CLUSTER_SECRETS}


def test_keyring_sources_are_managed_keys_or_declared_keyring_only() -> None:
    table = load_cluster_secrets_table(k8s_dir=FIXTURES)
    sources = [
        source for secret in table for entry in secret.entries for source in keyring_sources(entry)
    ]
    managed = set(keyring_names().values())
    assert (
        all(keyring_names()[s.option] == s.key for s in sources if s.option),
        {s.key for s in sources if not s.option} == keyring_only_keys(table),
        keyring_only_keys(table) & managed,
        keyring_only_keys(table),
    ) == (
        True,
        True,
        frozenset(),
        frozenset(
            {
                LLM_GATEWAY_MASTER_KEY,
                DEVOPS_CACHE_VALKEY_AUTH_KEY,
                DEVOPS_CACHE_VALKEY_SWEEP_KEY,
                DEVOPS_CACHE_VALKEY_BRAIN_KEY,
                DEVOPS_CACHE_VALKEY_AGENT_KEY,
                DEVOPS_CACHE_VALKEY_METRICS_KEY,
                MATTERMOST_DB_AUTH_KEY,
                SEARXNG_SERVER_KEY,
                SEARXNG_METRICS_AUTH_KEY,
                GRAFANA_RENDERER_AUTH_KEY,
                GRAFANA_SECURITY_KEY,
                # The admin password of the object store (#4750), by its name: the key is new.
                "seaweedfs_admin_password",
                # The passwords of the users of valkey-roadmap (#7294), by their names.
                "valkey_roadmap_brain",
                "valkey_roadmap_brainmcp",
                "valkey_roadmap_agent",
                "valkey_roadmap_metrics",
                # The passwords of the users router and sweep of valkey-roadmap (#4563).
                "valkey_roadmap_router",
                "valkey_roadmap_sweep",
                # Read-only bearer tokens for the roadmap Service API (#4586, ADR 0029). The
                # token `cli` is the credential service.api.cli_token (#4595).
                "roadmap_api_token_grafana",
                "roadmap_api_token_startpage",
                # The embedding-only key of the LLM gateway for brain-mcp (#9693), made in the gateway.
                "roadmap_brain_embedding_key",
            }
        ),
    )


def test_env_name_keys_of_devops_cli_feed_their_options() -> None:
    devops_cli = next(s for s in CLUSTER_SECRETS if s.ref == "devops/devops-cli")
    option_keys = [e.key for e in devops_cli.entries if e.key.startswith("DEVOPS_CLI_")]
    option_of = {variable: key for key, variable in option_env_vars().items()}
    assert {key: option_of.get(key) for key in option_keys} == {
        "DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY": "service.github_app.private_key",
        "DEVOPS_CLI_SERVICE_GITHUB_APP_WEBHOOK_SECRET": "service.github_app.webhook_secret",
        "DEVOPS_CLI_FIRECRAWL_API_KEY": "firecrawl.api_key",
        "DEVOPS_CLI_VALKEY_PASSWORD": "valkey.password",
        "DEVOPS_CLI_MCP_STAGE_TOKEN": "mcp.stage_token",
        "DEVOPS_CLI_MCP_IMPLEMENT_TOKEN": "mcp.implement_token",
        "DEVOPS_CLI_QDRANT_API_KEY": "qdrant.api_key",
        "DEVOPS_CLI_SERVICE_API_TOKENS": "service.api.tokens",
    }


@pytest.mark.usefixtures("keyring_store")
def test_no_table_secret_is_copied_back_by_sync(process_fake: Any) -> None:
    from devops_cli.k8s.credentials import sync_k8s_credentials
    from tests.support.fakes.process import ProcessAnswer

    process_fake.answer(
        ["kubectl", "get", "secret"],
        ProcessAnswer(stdout=json.dumps({"data": {}})),
    )
    sync_k8s_credentials(stack="all", save_to_keyring=False)
    read = [
        f"{call.argv[5]}/{call.argv[3]}"
        for call in process_fake.calls
        if len(call.argv) >= 6 and call.argv[:3] == ("kubectl", "get", "secret")
    ]
    assert (set(read) & TABLE_REFS, bool(read)) == (set(), True)
