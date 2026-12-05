"""Unit tests for devops config subcommands."""

from __future__ import annotations

import logging
import re
import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from typer.testing import CliRunner

from devops_cli.commands.config import app as config_app
from devops_cli.config.constants import CONST_GH_CLI
from devops_cli.config.env import credential
from devops_cli.config.settings import Settings
from devops_cli.exceptions.config import ConfigurationError
from devops_cli.k8s.cluster_secrets import load_cluster_secrets_table
from devops_cli.k8s.secret_push import EntryState, PushOptions, plan_push, secret_line
from tests.support.cluster_secret_fakes import FakeCluster
from tests.support.fakes.keyring import FakeKeyring
from tests.support.fakes.process import ProcessAnswer, ProcessFake
from tests.support.paths import REPO_ROOT

pytestmark = pytest.mark.usefixtures("keyring_store")

runner = CliRunner()


def test_config_show_command(keyring_store: FakeKeyring) -> None:
    """Verify devops config show displays table with masked secrets."""
    keyring_store.set_password("devops-cli", "grafana_token", "FAKE-12345")
    result = runner.invoke(config_app, ["show"])
    assert result.exit_code == 0
    assert "configuration" in result.output.lower()
    assert "set (****)" in result.output


def test_config_get_command(config: Callable[..., Path]) -> None:
    """Verify devops config get for values, secret warnings, and unknown keys."""
    config(github={"default_org": "my-org"})

    # Regular key
    res_ok = runner.invoke(config_app, ["get", "github.default_org"])
    assert res_ok.exit_code == 0
    assert "my-org" in res_ok.output

    # Secret key blocked
    res_sec = runner.invoke(config_app, ["get", "grafana.token"])
    assert res_sec.exit_code == 1
    assert "Secret keys cannot be retrieved" in res_sec.output

    # Unknown key
    res_unk = runner.invoke(config_app, ["get", "invalid.key.name"])
    assert res_unk.exit_code == 1
    assert "Unknown config key" in res_unk.output

    # JSON output for service.repos (#5159)
    config(service={"repos": ["octo/a", "octo/b"]})
    res_json = runner.invoke(config_app, ["get", "service.repos", "--json"])
    assert res_json.exit_code == 0
    assert res_json.output.strip() == '["octo/a","octo/b"]'


def test_config_set_command(keyring_store: FakeKeyring) -> None:
    """Verify devops config set for regular and secret keys and error branches."""
    # Set regular key
    res_set = runner.invoke(config_app, ["set", "github.default_org", "new-org"])
    assert res_set.exit_code == 0
    assert "github.default_org = new-org" in res_set.output

    # Set secret key
    res_sec = runner.invoke(config_app, ["set", "grafana.token", "FAKE-12345"])
    assert res_sec.exit_code == 0
    assert "stored in keyring" in res_sec.output

    # SecretStorageError
    keyring_store.locked = True
    res_err = runner.invoke(config_app, ["set", "grafana.token", "FAKE-12345"])
    assert res_err.exit_code == 1
    assert "Could not store secret" in res_err.output

    # Invalid key error
    res_inv = runner.invoke(config_app, ["set", "nonexistent.field", "val"])
    assert res_inv.exit_code == 1


def test_config_set_prompts_hidden_for_a_credential_without_a_value(
    keyring_store: FakeKeyring,
) -> None:
    """A credential typed at the hidden prompt goes to the keyring and is never echoed."""
    result = runner.invoke(config_app, ["set", "ai.api_key"], input="x\n")
    assert (result.exit_code, keyring_store.writes, "x" in result.output) == (
        0,
        {"ai_api_key": "x"},
        False,
    )


def test_config_set_requires_a_value_for_a_non_credential_key() -> None:
    result = runner.invoke(config_app, ["set", "ai.model"])
    assert result.exit_code == 2


@pytest.mark.usefixtures("environment_tree")
def test_generate_a_token(keyring_store: FakeKeyring) -> None:
    """`--generate` stores a hex token of 64 characters and prints no part of it."""
    result = runner.invoke(config_app, ["set", "valkey.password", "--generate"])

    stored = keyring_store.writes.get("valkey_password", "")
    assert (
        result.exit_code,
        re.fullmatch(r"[0-9a-f]{64}", stored) is not None,
        "valkey.password" in result.output,
        bool(stored) and stored in result.output,
    ) == (0, True, True, False), result.output


@pytest.fixture
def environment_tree(tmp_path: Path, config: Callable[..., Path]) -> None:
    """The one infra repo of `infra.repos`, whose tree holds the Secret table of the fixtures."""
    repo = tmp_path / "infra"
    (repo / ".devops").mkdir(parents=True)
    (repo / ".devops" / "project.toml").write_text('[kubernetes]\ndir = "k8s"\n', "utf-8")
    (repo / "k8s").mkdir()
    shutil.copy(REPO_ROOT / "tests" / "fixtures" / "cluster-secrets.toml", repo / "k8s")
    config(infra={"repos": [{"repo": "example-org/infra", "path": str(repo)}]})


def test_a_generator_of_the_environment_needs_the_tree(keyring_store: FakeKeyring) -> None:
    """A key that no product row generates reads the table of the tree, so with no tree the run
    names the way to give one and stores nothing (#7290)."""
    result = runner.invoke(config_app, ["set", "grafana.password", "--generate"])

    message = " ".join(f"{result.output} {result.exception}".split())
    assert (result.exit_code, "infra.repos" in message, keyring_store.writes) == (1, True, {})


@pytest.mark.usefixtures("environment_tree")
def test_a_typed_credential_has_no_generator(keyring_store: FakeKeyring) -> None:
    """A credential that no row of the cluster Secret table generates is refused (#3998)."""
    result = runner.invoke(config_app, ["set", "gemini.api_key", "--generate"])
    output = " ".join(result.output.split())
    assert (
        result.exit_code,
        keyring_store.writes,
        [
            name in output
            for name in (
                "qdrant.read_only_api_key",
                "qdrant.api_key",
                "runs.index_password",
                "valkey.password",
                "grafana.password",
            )
        ],
    ) == (1, {}, [True] * 5)


@pytest.mark.usefixtures("environment_tree")
def test_a_token_is_already_stored(keyring_store: FakeKeyring) -> None:
    """A stored value stays unless `--rotate` is given."""
    keyring_store.values["valkey_password"] = "stored-token-value-0001"
    result = runner.invoke(config_app, ["set", "valkey.password", "--generate"])
    assert (
        result.exit_code,
        "--rotate" in result.output,
        keyring_store.values["valkey_password"],
        keyring_store.writes,
    ) == (1, True, "stored-token-value-0001", {})


@pytest.mark.usefixtures("environment_tree")
def test_rotate_the_token(keyring_store: FakeKeyring) -> None:
    """`--rotate` replaces the stored value with a new one of the declared kind and length."""
    keyring_store.values["valkey_password"] = "stored-token-value-0001"
    result = runner.invoke(config_app, ["set", "valkey.password", "--generate", "--rotate"])

    rotated = keyring_store.values["valkey_password"]
    assert (
        result.exit_code,
        rotated != "stored-token-value-0001",
        re.fullmatch(r"[0-9a-f]{64}", rotated) is not None,
        rotated in result.output,
    ) == (0, True, True, False)


@pytest.mark.usefixtures("environment_tree")
def test_dry_run_of_a_generate(keyring_store: FakeKeyring) -> None:
    """A dry run prints the generator's shape and reads and writes nothing."""
    keyring_store.values["valkey_password"] = "stored-token-value-0001"
    result = runner.invoke(config_app, ["set", "valkey.password", "--generate", "--dry-run"])
    output = " ".join(result.output.split())
    assert (
        result.exit_code,
        "hex" in output,
        "32" in output,
        "****" in output,
        keyring_store.values["valkey_password"],
        keyring_store.reads,
    ) == (0, True, True, True, "stored-token-value-0001", [])


@pytest.mark.parametrize(
    ("extra", "named"),
    [
        pytest.param(["value"], "VALUE", id="value"),
        pytest.param(["--from-file", "KEY_PATH"], "--from-file", id="from-file"),
    ],
)
def test_a_typed_value_and_generate_together(
    keyring_store: FakeKeyring, tmp_path: Path, extra: list[str], named: str
) -> None:
    """A value and `--generate` name two sources of one value, so the run is a usage error."""
    source = tmp_path / "credential.txt"
    source.write_text("typed-value", encoding="utf-8")
    argv = [part.replace("KEY_PATH", str(source)) for part in extra]
    result = runner.invoke(config_app, ["set", "valkey.password", "--generate", *argv])
    assert (
        result.exit_code,
        "--generate" in result.output,
        named in result.output,
        keyring_store.writes,
    ) == (2, True, True, {})


def test_rotate_without_generate(keyring_store: FakeKeyring) -> None:
    """`--rotate` alone names no source of a value, so it is a usage error."""
    result = runner.invoke(config_app, ["set", "valkey.password", "--rotate"])
    assert (result.exit_code, "--generate" in result.output, keyring_store.writes) == (2, True, {})


@pytest.mark.usefixtures("environment_tree")
def test_the_plan_reads_a_stored_token(
    keyring_store: FakeKeyring, process_fake: ProcessFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """After a generate, the push takes the token from the keyring, not from its generator."""
    monkeypatch.setenv("DEVOPS_CLI_TELEMETRY_ENABLED", "false")
    monkeypatch.delenv("DEVOPS_CLI_HEADLESS_AUTH", raising=False)
    cluster = FakeCluster()
    process_fake.answer(lambda _call: True, ProcessAnswer(side_effect=cluster))

    generated = runner.invoke(config_app, ["set", "valkey.password", "--generate"])
    (row,) = [secret for secret in load_cluster_secrets_table() if secret.ref == "llm/valkey-auth"]
    plan = plan_push([row], PushOptions(context="test-ctx"))
    (entry,) = plan.secrets[0].entries
    line = secret_line(plan.secrets[0], preview=True)
    assert (
        generated.exit_code,
        entry.state,
        entry.entry.source.label,
        "would create" in line,
        "would generate" in line,
        keyring_store.writes["valkey_password"] in line,
    ) == (
        0,
        EntryState.CREATED,
        f"keyring {credential('valkey.password').keyring_name}",
        True,
        False,
        False,
    )


# A PEM-shaped value (RFC 7468) with a label no secret scanner takes for a real private key.
_PEM_SHAPED_SECRET = (
    "-----BEGIN EXAMPLE KEY-----\nZmFrZS1rZXktYm9keQ==\n-----END EXAMPLE KEY-----\n"
)


def _shows_the_secret(*captured: str) -> bool:
    return any(line in text for line in _PEM_SHAPED_SECRET.splitlines() for text in captured)


def test_config_set_stores_a_multi_line_secret_from_a_file_byte_for_byte(
    cli: Any,
    keyring_store: Any,
    isolate_devops_cli_config: Path,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A pem key typed at the one-line prompt kept only its first line (#1649)."""
    key_file = tmp_path / "app.private-key.pem"
    key_file.write_bytes(_PEM_SHAPED_SECRET.encode())
    caplog.set_level(logging.DEBUG)

    result = cli("config", "set", "ai.api_key", "--from-file", str(key_file))

    config_text = isolate_devops_cli_config.read_text(encoding="utf-8")
    assert (result.exit_code, keyring_store.writes) == (0, {"ai_api_key": _PEM_SHAPED_SECRET})
    assert not _shows_the_secret(result.output, caplog.text, config_text)


def test_config_set_stores_a_multi_line_secret_from_stdin_byte_for_byte(
    cli: Any, keyring_store: Any, caplog: pytest.LogCaptureFixture
) -> None:
    """`--from-file -` reads stdin to its end, so a piped key reaches the keyring whole."""
    caplog.set_level(logging.DEBUG)

    result = cli("config", "set", "ai.api_key", "--from-file", "-", input=_PEM_SHAPED_SECRET)

    assert (result.exit_code, keyring_store.writes) == (0, {"ai_api_key": _PEM_SHAPED_SECRET})
    assert not _shows_the_secret(result.output, caplog.text)


def _oversize_secret_file(tmp_path: Path) -> list[str]:
    from devops_cli.config.constants import CONST_SECRET_FILE_MAX_BYTES

    big = tmp_path / "big.pem"
    big.write_bytes(b"A" * (CONST_SECRET_FILE_MAX_BYTES + 1))
    return ["ai.api_key", "--from-file", str(big)]


def _secret_file(tmp_path: Path, content: bytes, *args: str) -> list[str]:
    path = tmp_path / "secret.pem"
    path.write_bytes(content)
    return [*args, "--from-file", str(path)]


@pytest.mark.parametrize(
    ("argv_for", "named_problem"),
    [
        pytest.param(
            lambda tmp: _secret_file(tmp, _PEM_SHAPED_SECRET.encode(), "ai.model"),
            "ai.model is not a credential",
            id="non-secret-key",
        ),
        pytest.param(
            lambda tmp: _secret_file(tmp, _PEM_SHAPED_SECRET.encode(), "ai.api_key", "inline"),
            "Give VALUE or --from-file, not both",
            id="positional-value",
        ),
        pytest.param(
            lambda tmp: _secret_file(tmp, b"", "ai.api_key"),
            "holds no value",
            id="empty-file",
        ),
        pytest.param(
            lambda tmp: _secret_file(tmp, b"\n \n", "ai.api_key"),
            "holds no value",
            id="blank-file",
        ),
        pytest.param(_oversize_secret_file, "is larger than", id="oversize-file"),
        pytest.param(
            lambda tmp: _secret_file(tmp, b"\xff\xfe-----BEGIN", "ai.api_key"),
            "is not UTF-8 text",
            id="not-text",
        ),
        pytest.param(
            lambda tmp: ["ai.api_key", "--from-file", str(tmp / "missing.pem")],
            "No such file or directory",
            id="missing-file",
        ),
    ],
)
def test_config_set_from_file_refuses_an_unusable_source_and_stores_nothing(
    cli: Any,
    keyring_store: Any,
    isolate_devops_cli_config: Path,
    tmp_path: Path,
    argv_for: Any,
    named_problem: str,
) -> None:
    config_before = isolate_devops_cli_config.read_text(encoding="utf-8")

    result = cli("config", "set", *argv_for(tmp_path))

    assert (result.exit_code, keyring_store.writes) == (2, {})
    assert named_problem in result.output
    assert isolate_devops_cli_config.read_text(encoding="utf-8") == config_before
    assert not _shows_the_secret(result.output)


def test_config_init_wizard_flow(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, process_fake: ProcessFake
) -> None:
    """Verify devops config init interactive setup wizard."""
    monkeypatch.setattr("shutil.which", lambda cmd, *a, **k: f"/usr/bin/{cmd}")
    process_fake.answer(
        [CONST_GH_CLI, "auth", "status"],
        ProcessAnswer(returncode=0, stdout="Logged in to github.com as testuser"),
    )
    with (
        patch("typer.confirm", return_value=True),
        patch(
            "typer.prompt",
            side_effect=[
                "test-org",
                str(tmp_path),
                "http://127.0.0.1:3000",
                "g_tok",
                "http://127.0.0.1:9090",
                "http://127.0.0.1:8080",
                "a_tok",
            ],
        ),
    ):
        result = runner.invoke(config_app, ["init"])
        assert result.exit_code == 0
        assert "setup wizard" in result.output
        assert "Configuration saved!" in result.output
    # The wizard reads gh's login and never copies its token anywhere.
    assert [c.argv for c in process_fake.calls if c.argv[:2] == (CONST_GH_CLI, "auth")] == [
        (CONST_GH_CLI, "auth", "status")
    ]


def test_config_init_without_gh_asks_for_no_token(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Without gh the wizard says to install it and log in; it no longer prompts for a PAT."""
    monkeypatch.setattr("shutil.which", lambda cmd, *a, **k: None)
    prompts = ["", str(tmp_path), "", "", ""]
    with patch("typer.prompt", side_effect=prompts) as prompt:
        result = runner.invoke(config_app, ["init"])
    assert (result.exit_code, "gh auth login" in result.output, prompt.call_count) == (
        0,
        True,
        len(prompts),
    )


def test_config_output_env_vars() -> None:
    """Verify devops config output / env command with table, export, and JSON formats."""
    # Table
    res_table = runner.invoke(config_app, ["output"])
    assert res_table.exit_code == 0
    assert "devops-cli environment variables" in res_table.output

    # Export
    res_export = runner.invoke(config_app, ["output", "--export"])
    assert res_export.exit_code == 0
    assert "export" in res_export.output

    # JSON
    res_json = runner.invoke(config_app, ["output", "--json"])
    assert res_json.exit_code == 0
    assert "DEVOPS_" in res_json.output


def test_config_auth_headless_and_audit_stream(
    isolate_data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify devops config auth-headless and audit-stream subcommands."""
    # Auth headless valid key
    res_auth = runner.invoke(config_app, ["auth-headless", "grafana.token", "FAKE-token"])
    assert res_auth.exit_code == 0
    assert "Ephemeral secret loaded" in res_auth.output

    # Auth headless invalid key
    res_auth_inv = runner.invoke(config_app, ["auth-headless", "invalid_key", "token"])
    assert res_auth_inv.exit_code == 1

    # Audit stream
    audit_file = isolate_data_dir / "audit.log"
    audit_file.write_text("r1\nr2\nr3\nr4\nr5\n", encoding="utf-8")
    monkeypatch.setenv("DEVOPS_CLI_AUDIT_LOG_DEST", str(audit_file))
    res_stream = runner.invoke(config_app, ["audit-stream", "https://example.com/logs"])
    assert res_stream.exit_code == 0
    assert "Streamed 5 audit record(s)" in res_stream.output


def test_config_extended_commands(process_fake: ProcessFake) -> None:
    """Verify config env alias and gh auth helpers."""
    from devops_cli.commands.config import _gh_auth_status

    # 1. Config env alias
    res_env = runner.invoke(config_app, ["env", "--json"])
    assert res_env.exit_code == 0
    assert "DEVOPS_" in res_env.output

    # 2. _gh_auth_status failure
    process_fake.answer(
        [CONST_GH_CLI, "auth", "status"],
        ProcessAnswer(side_effect=OSError("gh not found")),
    )
    assert _gh_auth_status() is False


def test_config_settings_and_keyring(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Test dotted_get, dotted_set, settings loading/saving, and token retrieval."""
    from devops_cli.config.settings import (
        dotted_get,
        dotted_set,
        get_active_config_path,
        get_ai_api_key,
        get_argocd_token,
        get_grafana_token,
        load_settings,
    )

    s = Settings()
    dotted_set(s, "ai.model", "qwen2.5-coder:14b")
    assert dotted_get(s, "ai.model") == "qwen2.5-coder:14b"
    with pytest.raises(AttributeError, match="has no attribute 'non'"):
        dotted_get(s, "non.existent.path")

    cfg_file = tmp_path / "config.yaml"
    cfg_file.write_text("ai:\n  model: qwen2.5-coder:14b\n", encoding="utf-8")
    monkeypatch.setenv("DEVOPS_CLI_CONFIG", str(cfg_file))
    assert get_active_config_path() == cfg_file.resolve()

    from devops_cli.exceptions.security import SecurityError

    monkeypatch.setenv("DEVOPS_CLI_CONFIG", "/etc/passwd")
    with pytest.raises(SecurityError) as raised:
        get_active_config_path()
    assert raised.value.error_code == "SECURITY_ERROR"

    monkeypatch.setenv("DEVOPS_CLI_CONFIG", "../../../etc/shadow")
    with pytest.raises(SecurityError) as raised:
        get_active_config_path()
    assert raised.value.error_code == "SECURITY_ERROR"

    monkeypatch.setenv("DEVOPS_CLI_CONFIG", str(cfg_file))

    loaded = load_settings()
    assert loaded.ai.model == "qwen2.5-coder:14b"

    # Token getters with ephemeral keyring storage
    monkeypatch.setenv("DEVOPS_CLI_HEADLESS_AUTH", "true")
    dotted_set(s, "ai.api_key", "ai-secret-123")
    dotted_set(s, "argocd.token", "argo-secret-123")
    dotted_set(s, "grafana.token", "grafana-secret-123")

    assert get_ai_api_key(loaded) == "ai-secret-123"
    assert get_argocd_token(loaded) == "argo-secret-123"
    assert get_grafana_token(loaded) == "grafana-secret-123"

    # Dotted set boolean, list, and top-level section guard
    dotted_set(s, "telemetry.enabled", "true")
    assert s.telemetry.enabled is True

    dotted_set(s, "sandbox.exclude_home_dir", "false")
    assert s.sandbox.exclude_home_dir is False
    assert dotted_get(s, "sandbox.exclude_home_dir") is False

    dotted_set(s, "sandbox.exclude_home_dir", "true")
    assert s.sandbox.exclude_home_dir is True
    assert dotted_get(s, "sandbox.exclude_home_dir") is True

    dotted_set(s, "ai.ollama_urls", "http://example.com:11434, http://example.com:11435")
    assert s.ai.ollama_urls == ["http://example.com:11434", "http://example.com:11435"]

    with pytest.raises(ConfigurationError, match="Cannot set top-level"):
        dotted_set(s, "ai", "invalid")

    # get_llm_client instantiation
    from devops_cli.ai.client import get_llm_client

    client = get_llm_client(task="chat")
    assert client is not None


def test_a_config_file_still_holding_the_removed_ai_durable_block_loads(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify the unread `ai.durable` block that older docs listed is ignored, not rejected."""
    from devops_cli.config.settings import load_settings, reset_settings_cache

    config_path = tmp_path / "config.yaml"
    config_path.write_text(
        "ai:\n  model: qwen2.5-coder:14b\n  durable:\n    engine: sqlite\n    task_queue: queue\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("DEVOPS_CLI_CONFIG", str(config_path))
    reset_settings_cache()

    loaded = load_settings()

    assert (loaded.ai.model, "durable" in loaded.ai.model_dump()) == ("qwen2.5-coder:14b", False)


def test_k8s_and_cloudflare_domain_configuration(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify k8s.domain and cloudflare domain/tunnel configuration and dotted access."""
    from devops_cli.config.settings import (
        dotted_get,
        dotted_set,
        load_settings,
    )

    s = Settings()
    dotted_set(s, "k8s.domain", "example.com")
    dotted_set(s, "cloudflare.domain", "example.com")
    dotted_set(s, "cloudflare.tunnel", "homelab")

    assert (
        dotted_get(s, "k8s.domain"),
        dotted_get(s, "cloudflare.domain"),
        dotted_get(s, "cloudflare.tunnel"),
        s.k8s.domain,
        s.cloudflare.domain,
        s.cloudflare.tunnel,
    ) == (
        "example.com",
        "example.com",
        "homelab",
        "example.com",
        "example.com",
        "homelab",
    )

    cfg_file = tmp_path / "config.yaml"
    cfg_file.write_text(
        "k8s:\n  domain: example.com\ncloudflare:\n  domain: example.com\n  tunnel: homelab\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("DEVOPS_CLI_CONFIG", str(cfg_file))
    loaded = load_settings()
    assert (
        loaded.k8s.domain,
        loaded.cloudflare.domain,
        loaded.cloudflare.tunnel,
    ) == ("example.com", "example.com", "homelab")


def _has_eight_char_part(value: str, *outputs: str) -> bool:
    parts = [value[i : i + 8] for i in range(max(0, len(value) - 7))]
    return any(part in text for part in parts for text in outputs)


@pytest.mark.usefixtures("environment_tree")
def test_generate_a_keyring_only_value_stores_it_without_printing(
    keyring_store: FakeKeyring,
) -> None:
    """`--generate` accepts a keyring-only generated key and prints no part of it (#8314)."""
    result = runner.invoke(config_app, ["set", "searxng_secret_key", "--generate"])

    stored = keyring_store.writes.get("searxng_secret_key", "")
    assert (
        result.exit_code,
        re.fullmatch(r"[0-9a-f]{64}", stored) is not None,
        _has_eight_char_part(stored, result.output),
    ) == (0, True, False)


@pytest.mark.usefixtures("environment_tree")
def test_rotate_a_keyring_only_value_replaces_it_without_printing(
    keyring_store: FakeKeyring,
) -> None:
    """`--generate --rotate` replaces a keyring-only key without printing any part (#8314)."""
    old_value = "alpha-bravo-charlie-delta-0001"
    keyring_store.values["grafana_renderer_token"] = old_value

    result = runner.invoke(config_app, ["set", "grafana_renderer_token", "--generate", "--rotate"])

    rotated = keyring_store.values["grafana_renderer_token"]
    assert (
        result.exit_code,
        rotated != old_value,
        len(rotated) >= 32,
        _has_eight_char_part(old_value, result.output),
        _has_eight_char_part(rotated, result.output),
    ) == (0, True, True, False, False)


@pytest.mark.usefixtures("environment_tree")
def test_dry_run_rotate_keyring_only_value_writes_nothing(
    keyring_store: FakeKeyring,
) -> None:
    """`--dry-run` preserves the known keyring value and writes nothing (#8314)."""
    known = "alpha-bravo-charlie-delta-0002"
    keyring_store.values["searxng_secret_key"] = known

    result = runner.invoke(
        config_app, ["set", "searxng_secret_key", "--generate", "--rotate", "--dry-run"]
    )

    assert (
        result.exit_code,
        keyring_store.writes,
        keyring_store.values["searxng_secret_key"],
        _has_eight_char_part(known, result.output),
    ) == (0, {}, known, False)


@pytest.mark.parametrize("with_tree", [False, True])
def test_unknown_key_with_generate_rotate_keeps_error(
    keyring_store: FakeKeyring,
    request: pytest.FixtureRequest,
    with_tree: bool,
) -> None:
    """A key matching no setting and no Secret row still fails with Unknown config key (#8314)."""
    if with_tree:
        request.getfixturevalue("environment_tree")
    result = runner.invoke(config_app, ["set", "no_such_key", "--generate", "--rotate"])

    assert result.exit_code != 0
    assert "Unknown config key: 'no_such_key'" in result.output
    assert keyring_store.writes == {}
