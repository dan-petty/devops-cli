"""Tests for cluster secrets row definitions (#6684)."""

from __future__ import annotations

from collections.abc import Sequence
from fnmatch import fnmatchcase
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

from devops_cli.config.constants import CONST_ROADMAP_BRAIN_ENDPOINT_USER
from devops_cli.config.env import env_var_for_option
from devops_cli.k8s.cluster_secrets import (
    CLUSTER_SECRETS,
    OPTIONAL_FEATURE_SECRETS,
    ROADMAP_STATE_VALKEY_ACL_TEMPLATE,
    ROADMAP_STATE_VALKEY_BRAINMCP_KEY,
    KeyringSource,
    QdrantJwtSource,
    SettingSource,
    Workload,
)
from devops_cli.roadmap.brain_store import OWNER_SCOPE, measure_hashes

if TYPE_CHECKING:
    from devops_cli.valkey.client import ValkeyClient

STACK = Path(__file__).parents[2] / "k8s" / "devops"
SETTINGS = (
    "renovate.github_app_id",
    "renovate.github_app_installation_id",
    "renovate.github_app_private_key",
)


def test_the_secret_row_holds_the_two_ids_and_the_key_under_their_variables() -> None:
    """The keys are the variables of the settings, so the init container takes the Secret with
    `envFrom`. A run reads the token at its start, so no workload restarts. Renovate is an optional
    feature: a push with no Renovate settings skips the three keys and does not fail the stack."""
    (row,) = (secret for secret in CLUSTER_SECRETS if secret.ref == "devops/renovate")
    entries = {entry.key: entry for entry in row.entries}
    app_id, installation_id, private_key = SETTINGS

    assert (
        row.stack,
        row.restarts,
        list(entries),
        entries[env_var_for_option(app_id) or ""].source,
        entries[env_var_for_option(installation_id) or ""].source,
        entries[env_var_for_option(private_key) or ""].source,
        [entry.key for entry in row.entries if entry.required],
        row.ref in OPTIONAL_FEATURE_SECRETS,
    ) == (
        "devops",
        (),
        [env_var_for_option(setting) for setting in SETTINGS],
        SettingSource(app_id),
        SettingSource(installation_id),
        KeyringSource.for_credential(private_key, multi_line=True),
        [],
        True,
    )


def test_cluster_secret_builders_reject_missing_sources() -> None:
    """`ValidationError` is raised when unvalidated secret models omit every source (#1877)."""
    import pytest

    from devops_cli.exceptions.validation import ValidationError
    from devops_cli.k8s.cluster_secrets import (
        DerivedInputModel,
        SecretEntryModel,
        _build_plain_source,
        _build_secret_entry,
    )

    with pytest.raises(ValidationError, match="derived input has no source"):
        _build_plain_source(DerivedInputModel.model_construct())
    with pytest.raises(ValidationError, match="entry has no source"):
        _build_secret_entry(SecretEntryModel.model_construct(key="K"))


BRAIN_MCP_KEYS = (
    "DEVOPS_CLI_ROADMAP_BRAIN_TOKEN",
    "DEVOPS_CLI_ROADMAP_STATE_PASSWORD",
    "DEVOPS_CLI_QDRANT_API_KEY",
    "DEVOPS_CLI_AI_API_KEY",
)


def _row(ref: str) -> Any:
    (row,) = (secret for secret in CLUSTER_SECRETS if secret.ref == ref)
    return row


def test_the_brain_mcp_row_holds_the_four_brain_values_and_no_other_key() -> None:
    """The keys are the variables of the credentials that the pod reads, so the exact-value rule
    covers each secret of the process (#9687). The pod restarts when a value changes."""
    row = _row("devops/brain-mcp")

    assert ([entry.key for entry in row.entries], row.restarts) == (
        list(BRAIN_MCP_KEYS),
        (Workload("deployment", "brain-mcp"),),
    )
    assert [entry.key for entry in row.entries] == [
        env_var_for_option(option)
        for option in (
            "roadmap.brain.token",
            "roadmap.state.password",
            "qdrant.api_key",
            "ai.api_key",
        )
    ]


def test_the_brain_mcp_token_is_its_own_credential_with_a_generator() -> None:
    """The token comes from `roadmap.brain.token` and never from `mcp.token`. The push can
    generate it."""
    entries = {entry.key: entry for entry in _row("devops/brain-mcp").entries}
    token = entries["DEVOPS_CLI_ROADMAP_BRAIN_TOKEN"]

    assert token.source == KeyringSource.for_credential("roadmap.brain.token")
    assert token.source != KeyringSource.for_credential("mcp.token")
    assert token.generator is not None


def test_the_brain_mcp_valkey_user_is_brainmcp_and_the_qdrant_key_reads_one_collection() -> None:
    """The store password is the one of the ACL user `brainmcp`. The Qdrant value is a JWT with
    the read claim for `devops_rag` only, signed with the admin key."""
    entries = {entry.key: entry for entry in _row("devops/brain-mcp").entries}
    store = entries["DEVOPS_CLI_ROADMAP_STATE_PASSWORD"].source
    qdrant = entries["DEVOPS_CLI_QDRANT_API_KEY"].source

    assert store == KeyringSource(ROADMAP_STATE_VALKEY_BRAINMCP_KEY)
    assert isinstance(qdrant, QdrantJwtSource)
    assert (qdrant.collection, qdrant.access) == ("devops_rag", "r")


def test_the_brain_mcp_gateway_key_has_its_own_keyring_entry_and_no_generator() -> None:
    """The gateway key of the pod is an embedding-only virtual key. It is never the `ai.api_key` of
    the person who runs the push, and the push cannot make it."""
    entry = {e.key: e for e in _row("devops/brain-mcp").entries}["DEVOPS_CLI_AI_API_KEY"]

    assert entry.source != KeyringSource.for_credential("ai.api_key")
    assert (entry.generator, entry.required, entry.adopt) == (None, False, False)


def test_the_brain_mcp_plan_names_four_keys_and_prints_no_value() -> None:
    """The label of each source names a keyring entry or a collection, never a value."""
    labels = [entry.source.label for entry in _row("devops/brain-mcp").entries]

    assert len(labels) == 4
    assert all("keyring" in label or "derived Qdrant JWT" in label for label in labels)


def test_the_rows_of_the_mcp_server_secret_do_not_change() -> None:
    """The brain row leaves `devops/mcp-server` as it was: the token and the two optional tokens."""
    assert [entry.key for entry in _row("devops/mcp-server").entries] == [
        "DEVOPS_CLI_MCP_TOKEN",
        "DEVOPS_CLI_ARGOCD_TOKEN",
        "DEVOPS_CLI_GRAFANA_TOKEN",
    ]


class _SizeRecorder:
    """A store client that keeps the commands of one pipeline and gives each key a size of 0."""

    def __init__(self) -> None:
        self.commands: list[tuple[Any, ...]] = []

    def pipeline(self, commands: Sequence[Sequence[Any]]) -> list[int]:
        self.commands.extend(tuple(command) for command in commands)
        return [0] * len(commands)


def _brainmcp_selectors() -> list[str]:
    """The key patterns of the `brainmcp` line of the aclfile, read (`%R~`) and read-write (`~`)."""
    (line,) = (
        line
        for line in ROADMAP_STATE_VALKEY_ACL_TEMPLATE.splitlines()
        if line.startswith(f"user {CONST_ROADMAP_BRAIN_ENDPOINT_USER} ")
    )
    return [word.split("~", 1)[1] for word in line.split() if word.startswith(("%R~", "~"))]


def test_brainmcp_may_measure_each_hash_that_the_brain_state_cycle_measures() -> None:
    """The state cycle of `brain-mcp` measures each brain hash with `MEMORY USAGE` in one
    pipeline as `brainmcp`, so one key outside its selectors fails the pipeline with `NOPERM` and
    the cycle sends no gauge (#10904)."""
    client = _SizeRecorder()

    measure_hashes(cast("ValkeyClient", client), (OWNER_SCOPE, "example/app"))

    keys = [command[2] for command in client.commands]
    selectors = _brainmcp_selectors()
    assert {command[:2] for command in client.commands} == {("MEMORY", "USAGE")}
    assert [key for key in keys if not any(fnmatchcase(key, s) for s in selectors)] == []


def test_only_the_brain_mcp_deployment_logs_in_as_the_user_of_the_brain_endpoint() -> None:
    """A process that logs in as this user serves private entries (#11659), so no other workload of
    the stack names it, and its password is in the Secrets of the endpoint and the store only."""
    named = f"value: {CONST_ROADMAP_BRAIN_ENDPOINT_USER}\n"
    manifests = [path for path in STACK.rglob("*.yaml") if named in path.read_text("utf-8")]
    password = KeyringSource(ROADMAP_STATE_VALKEY_BRAINMCP_KEY)
    rows = [
        row.ref for row in CLUSTER_SECRETS if password in [entry.source for entry in row.entries]
    ]

    assert [path.relative_to(STACK).as_posix() for path in manifests] == [
        "brain-mcp/deployment.yaml"
    ]
    assert rows == ["devops/valkey-roadmap-auth", "devops/brain-mcp"]


def test_sweep_acl_grants_every_roadmap_state_key_and_rename() -> None:
    """The `sweep` user writes every roadmap state key kind that sweep rows and metrics write,
    plus `+rename` after `-@dangerous` for atomic read-model swaps (#11133)."""
    from devops_cli.github.repo_ref import RepoRef, service_key
    from devops_cli.roadmap.sweep import SWEEP_ROWS

    (line,) = (
        entry
        for entry in ROADMAP_STATE_VALKEY_ACL_TEMPLATE.splitlines()
        if entry.startswith("user sweep ")
    )
    tokens = line.split()
    write_patterns = [tok[1:] for tok in tokens if tok.startswith("~")]

    assert SWEEP_ROWS
    assert "~roadmap:v1:*" not in tokens
    assert "+rename" in tokens
    assert tokens.index("+rename") > tokens.index("-@dangerous")

    ref = RepoRef("example/app")
    keys = (
        ref.valkey_key("sched"),
        ref.valkey_key("release"),
        ref.valkey_key("item", "1"),
        ref.valkey_key("items"),
        ref.valkey_key("items", "tmp-swap"),
        ref.valkey_key("run", "probe"),
        ref.valkey_key("runs"),
        ref.valkey_key("runs", "item-1"),
        service_key("runs", "all"),
    )
    missing = [key for key in keys if not any(fnmatchcase(key, pat) for pat in write_patterns)]
    assert missing == []
