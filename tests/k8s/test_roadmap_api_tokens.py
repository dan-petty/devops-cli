"""Tests for cluster secret declaration and push plan of roadmap API tokens (#4586)."""

from __future__ import annotations

import json

import pytest

from devops_cli.k8s.cluster_secrets import (
    CLUSTER_SECRETS,
    DerivedSource,
    KeyringSource,
    SecretGenerator,
)
from devops_cli.k8s.secret_push import EntryState, PushOptions, plan_push
from tests.support.cluster_secret_fakes import APP_KEY, FakeCluster
from tests.support.fakes.keyring import FakeKeyring
from tests.support.fakes.process import ProcessAnswer, ProcessFake

pytestmark = pytest.mark.usefixtures("environment_repo")

INPUT_KEYRING_KEYS = (
    "roadmap_api_token_grafana",
    "roadmap_api_token_startpage",
    "roadmap_api_token_cli",
)


def test_devops_cli_secret_declares_derived_tokens_and_three_generated_inputs() -> None:
    """Secret `devops/devops-cli` declares `DEVOPS_CLI_SERVICE_API_TOKENS` as a `DerivedSource` over 3 generated inputs."""
    (row,) = (s for s in CLUSTER_SECRETS if s.ref == "devops/devops-cli")
    entries = {e.key: e for e in row.entries}

    derived_entry = entries["DEVOPS_CLI_SERVICE_API_TOKENS"]
    assert isinstance(derived_entry.source, DerivedSource)
    assert {
        src.key for src in derived_entry.source.inputs.values() if isinstance(src, KeyringSource)
    } == set(INPUT_KEYRING_KEYS)

    input_entries = [
        e
        for e in row.entries
        if isinstance(e.source, KeyringSource) and e.source.key in INPUT_KEYRING_KEYS
    ]
    assert len(input_entries) == 3
    for entry in input_entries:
        assert entry.generator == SecretGenerator("urlsafe", 32)


def test_push_plan_with_empty_keyring_generates_three_inputs_and_valid_json_map(
    monkeypatch: pytest.MonkeyPatch,
    process_fake: ProcessFake,
    keyring_store: FakeKeyring,
) -> None:
    """Planning `devops/devops-cli` with empty token keyring entries generates the 3 inputs and valid JSON map in `devops` only."""
    monkeypatch.setenv("DEVOPS_CLI_TELEMETRY_ENABLED", "false")
    monkeypatch.setenv("K8S_CONTEXT", "test-ctx")
    fake_cluster = FakeCluster()
    process_fake.answer(lambda _call: True, ProcessAnswer(side_effect=fake_cluster))
    keyring_store.values["service_github_app_private_key"] = APP_KEY

    (row,) = (s for s in CLUSTER_SECRETS if s.ref == "devops/devops-cli")
    push_plan = plan_push([row], PushOptions(context="test-ctx", strict_namespaces=True))

    assert len(push_plan.secrets) == 1
    assert push_plan.secrets[0].secret.namespace == "devops"
    by_key = {ep.entry.key: ep for ep in push_plan.secrets[0].entries}
    for key in (
        "ROADMAP_API_TOKEN_GRAFANA",
        "ROADMAP_API_TOKEN_STARTPAGE",
        "ROADMAP_API_TOKEN_CLI",
    ):
        assert by_key[key].state is EntryState.GENERATED
        assert by_key[key].value

    derived = by_key["DEVOPS_CLI_SERVICE_API_TOKENS"]
    assert derived.state is EntryState.CREATED
    assert derived.value is not None
    parsed = json.loads(derived.value)
    assert set(parsed) == {"grafana", "startpage", "cli"}
    assert parsed["grafana"] == by_key["ROADMAP_API_TOKEN_GRAFANA"].value
    assert parsed["startpage"] == by_key["ROADMAP_API_TOKEN_STARTPAGE"].value
    assert parsed["cli"] == by_key["ROADMAP_API_TOKEN_CLI"].value
    assert not any(
        s.namespace != "devops"
        and any(
            isinstance(e.source, KeyringSource) and e.source.key in INPUT_KEYRING_KEYS
            for e in s.entries
        )
        for s in CLUSTER_SECRETS
    )
