"""Unit tests for sensitive-value redaction in `devops_cli.tf.output` (#7061)."""

from __future__ import annotations

from devops_cli.tf.output import (
    REDACTED_SENSITIVE_VALUE,
    format_redacted_table,
    is_sensitive_output,
    redact_sensitive_outputs,
)


def test_redact_sensitive_outputs_replaces_sensitive_values_without_mutating_input() -> None:
    raw = {
        "api_secret": {"sensitive": True, "type": "string", "value": "top-secret-token"},
        "cluster_name": {"sensitive": False, "type": "string", "value": "homelab-k3s"},
    }
    redacted = redact_sensitive_outputs(raw)

    assert redacted == {
        "api_secret": {"sensitive": True, "type": "string", "value": REDACTED_SENSITIVE_VALUE},
        "cluster_name": {"sensitive": False, "type": "string", "value": "homelab-k3s"},
    }
    assert raw["api_secret"]["value"] == "top-secret-token"


def test_redact_sensitive_outputs_passes_non_mapping_unchanged() -> None:
    assert redact_sensitive_outputs("plain-text") == "plain-text"


def test_is_sensitive_output_checks_named_and_any_entries() -> None:
    raw = {
        "api_secret": {"sensitive": True, "value": "secret"},
        "cluster_name": {"sensitive": False, "value": "homelab-k3s"},
    }
    assert is_sensitive_output(raw, "api_secret") is True
    assert is_sensitive_output(raw, "cluster_name") is False
    assert is_sensitive_output(raw, "missing") is False
    assert is_sensitive_output(raw, None) is True
    assert is_sensitive_output({"plain": {"sensitive": False, "value": "ok"}}, None) is False
    assert is_sensitive_output("not-a-mapping", None) is False


def test_format_redacted_table_hides_sensitive_values_and_keeps_plain_values() -> None:
    raw = {
        "api_secret": {"sensitive": True, "value": "top-secret-token"},
        "cluster_name": {"sensitive": False, "value": "homelab-k3s"},
    }
    rendered = format_redacted_table(raw)
    assert "api_secret = (sensitive value)" in rendered
    assert "cluster_name = homelab-k3s" in rendered
    assert "top-secret-token" not in rendered
    assert format_redacted_table(raw, name="api_secret") == "(sensitive value)\n"
    assert format_redacted_table(raw, name="cluster_name") == "homelab-k3s\n"
