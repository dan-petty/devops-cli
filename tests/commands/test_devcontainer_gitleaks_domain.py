"""Tests for devcontainer setup provisioning `.data/gitleaks/domain.toml` (#10002)."""

from __future__ import annotations

import re
import stat
import tomllib
from pathlib import Path

import pytest
from typer.testing import CliRunner

from devops_cli.commands.devcontainer import app
from devops_cli.exceptions import ConfigurationError
from devops_cli.security.gitleaks import render_gitleaks_domain_config
from tests.support.fakes.process import ProcessFake


def test_post_start_writes_gitleaks_domain_config_when_domain_configured(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    isolate_devops_cli_config: Path,
    process_fake: ProcessFake,
) -> None:
    """`devops devcontainer post-start` writes `.data/gitleaks/domain.toml` with mode 0600 and a
    standalone `configured-domain` rule without printing the domain value (#10002)."""
    fake_home = tmp_path / "home"
    fake_home.mkdir()
    monkeypatch.setenv("HOME", str(fake_home))
    monkeypatch.setenv("DEVOPS_MINIKUBE_AUTOSTART", "false")
    monkeypatch.setenv("DEVOPS_CLI_K8S_DOMAIN", "example.com")
    monkeypatch.delenv("DEVOPS_CLI_CLOUDFLARE_DOMAIN", raising=False)

    runner = CliRunner()
    result = runner.invoke(app, ["post-start", "--workspace", str(tmp_path)])

    assert result.exit_code == 0
    assert "example.com" not in result.output
    assert "Wrote gitleaks-domain hook config" in result.output

    config_path = tmp_path / ".data" / "gitleaks" / "domain.toml"
    assert config_path.is_file()
    assert stat.S_IMODE(config_path.stat().st_mode) == 0o600

    parsed = tomllib.loads(config_path.read_text(encoding="utf-8"))
    assert "extend" not in parsed
    assert "allowlist" not in parsed
    rules = parsed["rules"]
    assert len(rules) == 1
    assert rules[0]["id"] == "configured-domain"

    pattern = re.compile(rules[0]["regex"])
    assert pattern.search("https://app.example.com/status")
    assert pattern.search("tests/a.txt: EXAMPLE.COM")
    assert not pattern.search("https://example.org/status")
    assert not pattern.search("https://notexample.com/status")


def test_post_start_warns_once_when_no_domain_is_configured(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    isolate_devops_cli_config: Path,
    process_fake: ProcessFake,
) -> None:
    """When no domain is configured, `devops devcontainer post-start` prints one notice that the
    `gitleaks-domain` hook check is off and writes no config file (#10002)."""
    fake_home = tmp_path / "home"
    fake_home.mkdir()
    monkeypatch.setenv("HOME", str(fake_home))
    monkeypatch.setenv("DEVOPS_MINIKUBE_AUTOSTART", "false")
    monkeypatch.delenv("DEVOPS_CLI_K8S_DOMAIN", raising=False)
    monkeypatch.delenv("DEVOPS_CLI_CLOUDFLARE_DOMAIN", raising=False)

    runner = CliRunner()
    result = runner.invoke(app, ["post-start", "--workspace", str(tmp_path)])

    assert result.exit_code == 0
    assert result.output.count("gitleaks-domain hook check is off") == 1
    assert not (tmp_path / ".data" / "gitleaks" / "domain.toml").exists()


def test_render_gitleaks_domain_config_deduplicates_multiple_domains() -> None:
    """`render_gitleaks_domain_config` deduplicates domains and matches every configured domain."""
    rendered = render_gitleaks_domain_config(["example.com.", "example.com", "sub.example.net"])
    parsed = tomllib.loads(rendered)
    pattern = re.compile(parsed["rules"][0]["regex"])

    assert pattern.search("api.example.com")
    assert pattern.search("host=sub.example.net")
    assert not pattern.search("example.org")


def test_render_gitleaks_domain_config_rejects_empty_domains() -> None:
    """`render_gitleaks_domain_config` raises ConfigurationError when given no non-empty domains."""
    with pytest.raises(ConfigurationError, match="At least one non-empty domain"):
        render_gitleaks_domain_config(["", "   "])
