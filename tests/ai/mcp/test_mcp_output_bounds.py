"""Tests for MCP output secret masking, JSON record bounding, and line-boundary truncation (#9766)."""

from __future__ import annotations

import json
from typing import Any

import pytest

from devops_cli.ai.mcp.server import (
    _bound_output,
    k8s_tempo_info,
    scan_uv_audit,
    security_intel_network,
    security_intel_package,
)
from devops_cli.ai.tools import builtin_tools
from devops_cli.config.constants import CONST_MCP_MAX_COMMAND_OUTPUT_CHARS
from devops_cli.config.defaults import DEFAULT_TRUNCATION_SUFFIX
from devops_cli.security import sanitizer


def test_hand_written_tools_mask_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    """Hand-written native tools mask secrets before returning text."""
    fake_token = "ghp_" + "A" * 36
    monkeypatch.setattr(builtin_tools, "scan_osv", lambda **_kwargs: f"token={fake_token}")
    monkeypatch.setattr(
        builtin_tools, "check_threat_intel", lambda **_kwargs: f"token={fake_token}"
    )
    monkeypatch.setattr(builtin_tools, "scan_uv_audit", lambda **_kwargs: f"token={fake_token}")

    outputs = [
        security_intel_package("requests", "2.0.0", "PyPI"),
        security_intel_network("192.0.2.1"),
        scan_uv_audit("."),
    ]
    for out in outputs:
        assert fake_token not in out


def test_hand_written_tools_route_through_mask_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    """All four hand-written text tools call `devops_cli.security.sanitizer.mask_secrets`."""
    fixed = "MASKED_SENTINEL"
    monkeypatch.setattr(sanitizer, "mask_secrets", lambda _text: fixed)
    monkeypatch.setattr(builtin_tools, "scan_osv", lambda **_kwargs: "raw-osv")
    monkeypatch.setattr(builtin_tools, "check_threat_intel", lambda **_kwargs: "raw-threat")
    monkeypatch.setattr(builtin_tools, "scan_uv_audit", lambda **_kwargs: "raw-audit")

    assert k8s_tempo_info() == fixed
    assert security_intel_package("requests", "2.0.0", "PyPI") == fixed
    assert security_intel_network("192.0.2.1") == fixed
    assert scan_uv_audit(".") == fixed


def test_json_list_over_bound_keeps_valid_json_with_dropped_count() -> None:
    """A JSON list over 4000 chars becomes valid JSON with `records` and `_meta.dropped`."""
    items = [{"id": i, "summary": f"record-payload-{i:04d}-" + "x" * 30} for i in range(120)]
    raw = json.dumps(items)
    assert len(raw) > CONST_MCP_MAX_COMMAND_OUTPUT_CHARS

    bounded = _bound_output(raw)

    assert len(bounded) <= CONST_MCP_MAX_COMMAND_OUTPUT_CHARS
    parsed = json.loads(bounded)
    assert len(parsed["records"]) < 120
    assert parsed["_meta"]["dropped"] == 120 - len(parsed["records"])
    assert parsed["records"] == items[: len(parsed["records"])]


def test_json_object_over_bound_drops_from_longest_list_and_keeps_other_fields() -> None:
    """A JSON object over 4000 chars drops items from its longest list and preserves sibling keys."""
    series = [{"idx": i, "metric": f"series-value-{i:04d}-" + "y" * 30} for i in range(120)]
    payload: dict[str, Any] = {
        "status": "ok",
        "tags": ["alpha", "beta"],
        "series": series,
    }
    raw = json.dumps(payload)
    assert len(raw) > CONST_MCP_MAX_COMMAND_OUTPUT_CHARS

    bounded = _bound_output(raw)

    assert len(bounded) <= CONST_MCP_MAX_COMMAND_OUTPUT_CHARS
    parsed = json.loads(bounded)
    assert len(parsed["series"]) < 120
    assert parsed["_meta"]["dropped"] == 120 - len(parsed["series"])
    assert parsed["tags"] == ["alpha", "beta"]
    assert parsed["status"] == "ok"


def test_text_over_bound_cuts_at_complete_line_boundary() -> None:
    """Plain text over 4000 chars keeps whole lines before the truncation note."""
    input_lines = [f"line-{i:04d}-" + "a" * 30 for i in range(200)]
    raw = "\n".join(input_lines)
    assert len(raw) > CONST_MCP_MAX_COMMAND_OUTPUT_CHARS

    bounded = _bound_output(raw)

    assert len(bounded) <= CONST_MCP_MAX_COMMAND_OUTPUT_CHARS
    assert bounded.endswith(DEFAULT_TRUNCATION_SUFFIX)
    prefix = bounded[: -len(DEFAULT_TRUNCATION_SUFFIX)]
    kept_lines = prefix.splitlines()
    assert kept_lines
    assert kept_lines == input_lines[: len(kept_lines)]


def test_one_line_over_bound_returns_truncation_note_alone() -> None:
    """A single line longer than 4000 chars yields the truncation note alone."""
    raw = "z" * 5000

    bounded = _bound_output(raw)

    assert bounded == DEFAULT_TRUNCATION_SUFFIX


def test_json_object_without_list_over_bound_falls_back_to_line_bound() -> None:
    """An indented JSON object with no list field over 4000 chars falls back to line-bounded text."""
    obj = {f"field_{i:03d}": "v" * 30 for i in range(120)}
    raw = json.dumps(obj, indent=2)
    input_lines = raw.splitlines()
    assert len(raw) > CONST_MCP_MAX_COMMAND_OUTPUT_CHARS

    bounded = _bound_output(raw)

    assert len(bounded) <= CONST_MCP_MAX_COMMAND_OUTPUT_CHARS
    assert bounded.endswith(DEFAULT_TRUNCATION_SUFFIX)
    prefix = bounded[: -len(DEFAULT_TRUNCATION_SUFFIX)]
    kept_lines = prefix.splitlines()
    assert kept_lines
    assert kept_lines == input_lines[: len(kept_lines)]


def test_json_object_whose_non_list_fields_exceed_bound_falls_back_to_line_bound() -> None:
    """When dropping all records still exceeds the bound, `_bound_output` falls back to line cutting."""
    payload = {
        "blob": "w" * 4200,
        "items": [1, 2, 3],
    }
    raw = json.dumps(payload, indent=2)

    bounded = _bound_output(raw)

    assert len(bounded) <= CONST_MCP_MAX_COMMAND_OUTPUT_CHARS
    assert bounded.endswith(DEFAULT_TRUNCATION_SUFFIX)
