"""Unit tests for telemetry tag deduplication and OTel semantic convention normalization."""

from __future__ import annotations

from typing import Any

import pytest
from typer.testing import CliRunner

from devops_cli.core.cli import new_typer
from devops_cli.telemetry.tracer import (
    _normalize_and_deduplicate_attributes,
    get_tracer,
    reset_tracer,
)


@pytest.fixture(autouse=True)
def clean_tracer(monkeypatch: pytest.MonkeyPatch, config: Any) -> list[tuple[str, dict[str, Any]]]:
    """Capture all emitted OTel payloads."""
    from devops_cli.telemetry.exporter import OtlpSignal
    from tests.support.fakes.otlp import decode_export

    config(telemetry={"enabled": True})
    reset_tracer()
    sent_payloads: list[tuple[str, dict[str, Any]]] = []
    tracer = get_tracer()
    monkeypatch.setattr(
        tracer,
        "export_encoded",
        lambda sig, body, ct: (
            sent_payloads.append((str(OtlpSignal(sig)), decode_export(OtlpSignal(sig), body, ct))),
            True,
        )[1],
    )
    return sent_payloads


def test_normalize_and_deduplicate_attributes_removes_duplicate_tags() -> None:
    """Each legacy name moves to its semantic convention name, and no legacy name stays beside
    it (#9266)."""
    attrs: dict[str, Any] = {
        "cli.function": "my_module.my_func",
        "cli.error": "Something went wrong",
        "cli.command": "test-cmd",
        "git.branch": "feat/my-branch",
        "vcs.commit": "1234567890abcdef",
        "k8s.context": "example-cluster",
        "k8s.namespace": "example-namespace",
        "subprocess.bin": "git",
        "subprocess.exit_code": 0,
    }

    _normalize_and_deduplicate_attributes(attrs)

    assert attrs == {
        "code.function": "my_module.my_func",
        "error.message": "Something went wrong",
        "cli.command": "test-cmd",
        "vcs.ref.name": "feat/my-branch",
        "vcs.revision_id": "1234567890abcdef",
        "k8s.cluster.name": "example-cluster",
        "k8s.namespace.name": "example-namespace",
        "process.executable.name": "git",
        "process.exit.code": 0,
    }


def test_traced_subcommand_records_clean_qualname(
    clean_tracer: list[tuple[str, dict[str, Any]]],
) -> None:
    """Verify that OTelTyper subcommands record actual handler function, never _lazy_proxy."""
    app = new_typer()
    sub_app = new_typer()

    @sub_app.command(name="ping")
    def ping_command() -> None:
        print("pong")

    app.add_typer(sub_app, name="network")

    runner = CliRunner()
    res = runner.invoke(app, ["network", "ping"])
    assert res.exit_code == 0
    get_tracer().flush()

    trace_payloads = [p for path, p in clean_tracer if path == "/v1/traces"]
    assert len(trace_payloads) >= 1

    all_emitted_spans = [
        s for p in trace_payloads for s in p["resourceSpans"][0]["scopeSpans"][0]["spans"]
    ]
    for span in all_emitted_spans:
        attrs = {a["key"]: str(next(iter(a["value"].values()))) for a in span.get("attributes", [])}
        func = attrs.get("code.function", "")
        cli_func = attrs.get("cli.function", "")
        assert not func.endswith("_lazy_proxy")
        assert "OTelTyper.add_typer" not in func
        assert "_lazy_proxy" not in cli_func
