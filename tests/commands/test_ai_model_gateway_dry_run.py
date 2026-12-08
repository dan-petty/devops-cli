"""Tests for dry-run request plans and classifications across 18 AI model and gateway commands.

Issue #2241: The dry-run rule (#412) states that a dry run makes no external request and
returns the requests that the real run would make.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from devops_cli.commands.ai import (
    agents,
    chat,
    chat_eval_cmd,
    models,
    prewarm,
    prompt_eval_cmd,
)
from devops_cli.commands.ai import (
    test as ai_test_cmd,
)
from devops_cli.commands.ai_chaos import run_chaos_model_cmd
from devops_cli.commands.ai_gateway import (
    connect_cmd,
    failover_cmd,
    info_cmd,
    load_cmd,
    probe_backend_cmd,
    render_cmd,
    status_cmd,
    tune_cmd,
)
from devops_cli.commands.benchmark import run_benchmark
from devops_cli.main import app
from tests.support.dry_run_classes import misclassified
from tests.support.k8s_tree import write_gateway_render_inputs

pytestmark = pytest.mark.usefixtures("refuse_requests")

runner = CliRunner()

REQUEST_PLAN_COMMANDS = [
    ("ai agents", agents, ["ai", "agents", "--dry-run"]),
    ("ai benchmark", run_benchmark, ["ai", "benchmark", "--dry-run"]),
    ("ai chaos-model", run_chaos_model_cmd, ["ai", "chaos-model", "--dry-run"]),
    ("ai chat", chat, ["ai", "chat", "--dry-run"]),
    ("ai chat-eval", chat_eval_cmd, ["ai", "chat-eval", "--dry-run"]),
    ("ai gateway connect", connect_cmd, ["ai", "gateway", "connect", "--dry-run"]),
    ("ai gateway load", load_cmd, ["ai", "gateway", "load", "--dry-run"]),
    (
        "ai gateway probe-backend",
        probe_backend_cmd,
        ["ai", "gateway", "probe-backend", "ollama", "--dry-run"],
    ),
    ("ai gateway model info", info_cmd, ["ai", "gateway", "model", "info", "--dry-run"]),
    ("ai gateway status", status_cmd, ["ai", "gateway", "status", "--dry-run"]),
    ("ai gateway tune", tune_cmd, ["ai", "gateway", "tune", "--dry-run"]),
    ("ai models", models, ["ai", "models", "--dry-run"]),
    ("ai prewarm", prewarm, ["ai", "prewarm", "--dry-run"]),
    ("ai prompt-eval", prompt_eval_cmd, ["ai", "prompt-eval", "--dry-run"]),
    ("ai test", ai_test_cmd, ["ai", "test", "--dry-run"]),
]

NO_EXTERNAL_REQUEST_COMMANDS = [
    (
        "ai gateway failover",
        failover_cmd,
        ["--dry-run", "ai", "gateway", "failover", "devops-chat"],
    ),
    ("ai gateway render", render_cmd, ["--dry-run", "ai", "gateway", "render"]),
]


def test_commands_carry_their_dry_run_class() -> None:
    """Model and gateway commands carry request-plan, and failover and render no-external-request."""
    assert misclassified(REQUEST_PLAN_COMMANDS, "request-plan") == {}
    assert misclassified(NO_EXTERNAL_REQUEST_COMMANDS, "no-external-request") == {}


@pytest.mark.parametrize("name,callback,argv", REQUEST_PLAN_COMMANDS)
def test_request_plan_commands_run_cleanly(name: str, callback: Any, argv: list[str]) -> None:
    """Execute each request-plan command with --dry-run and verify clean exit and plan output."""
    result = runner.invoke(app, argv)
    assert result.exit_code == 0, f"{name} failed with {result.output}"
    assert "Plan for" in result.output, (
        f"Expected 'Plan for' header in {name} output, got: {result.output}"
    )


def test_ai_gateway_failover_dry_run_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify ai gateway failover --dry-run prints preview and modifies no state file."""
    fake_state_file = tmp_path / "gateway_state.json"

    def _block_save(*args: Any, **kwargs: Any) -> None:
        raise AssertionError("State file save attempted during failover dry-run preview")

    from devops_cli.ai import gateway

    monkeypatch.setattr(gateway, "_save_gateway_state", _block_save)

    result = runner.invoke(app, ["ai", "gateway", "failover", "devops-chat", "--dry-run"])
    assert result.exit_code == 0, f"failover --dry-run failed: {result.output}"
    assert "Model Failover Execution" in result.output
    assert "Simulated: True (dry run)" in result.output
    assert not fake_state_file.exists()


def test_ai_gateway_failover_reset_dry_run(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify ai gateway failover --reset --dry-run prints reset preview and saves nothing."""

    def _block_save(*args: Any, **kwargs: Any) -> None:
        raise AssertionError("State file save attempted during failover reset dry run")

    from devops_cli.ai import gateway

    monkeypatch.setattr(gateway, "_save_gateway_state", _block_save)

    result = runner.invoke(app, ["ai", "gateway", "failover", "--reset", "--dry-run"])
    assert result.exit_code == 0, f"failover --reset --dry-run failed: {result.output}"
    assert "Model Failover Reset" in result.output


def test_ai_gateway_render_no_external_request(tmp_path: Path) -> None:
    """Verify ai gateway render runs normally under devops --dry-run."""
    write_gateway_render_inputs(tmp_path)

    result = runner.invoke(
        app, ["--dry-run", "ai", "gateway", "render", "--k8s-dir", str(tmp_path)]
    )

    assert result.exit_code == 0, f"render failed under --dry-run: {result.output}"


def test_ai_gateway_status_json_dry_run() -> None:
    """Verify ai gateway status returns GatewayStatus model dump with dry_run=True when format=json."""
    result = runner.invoke(app, ["ai", "gateway", "status", "--dry-run", "--format", "json"])
    assert result.exit_code == 0, f"status --format json failed: {result.output}"
    data = json.loads(result.output)
    assert data.get("dry_run") is True
    assert "requests" in data
    assert len(data["requests"]) > 0


def test_ai_gateway_tune_json_dry_run() -> None:
    """Verify ai gateway tune returns TuneReport model dump with dry_run=True when format=json."""
    result = runner.invoke(app, ["ai", "gateway", "tune", "--dry-run", "--format", "json"])
    assert result.exit_code == 0, f"tune --format json failed: {result.output}"
    data = json.loads(result.output)
    assert data.get("dry_run") is True
    assert "requests" in data
    assert len(data["requests"]) > 0


def test_ai_gateway_load_json_dry_run() -> None:
    """Verify ai gateway load returns PoolLoad model dump with dry_run=True when format=json."""
    result = runner.invoke(app, ["ai", "gateway", "load", "--dry-run", "--format", "json"])
    assert result.exit_code == 0, f"load --format json failed: {result.output}"
    data = json.loads(result.output)
    assert data.get("dry_run") is True
    assert "requests" in data
    assert len(data["requests"]) > 0


def test_ai_chaos_model_json_dry_run() -> None:
    """Verify ai chaos-model returns ModelChaosReport with dry_run=True when format=json."""
    result = runner.invoke(app, ["ai", "chaos-model", "--dry-run", "--format", "json"])
    assert result.exit_code == 0, f"chaos-model --format json failed: {result.output}"
    data = json.loads(result.output)
    assert data.get("dry_run") is True
    assert "requests" in data
    assert len(data["requests"]) > 0


def test_ai_benchmark_json_dry_run() -> None:
    """Verify ai benchmark returns BenchmarkReport with is_dry_run=True when format=json."""
    result = runner.invoke(app, ["ai", "benchmark", "--dry-run", "--format", "json"])
    assert result.exit_code == 0, f"benchmark --format json failed: {result.output}"
    data = json.loads(result.output)
    assert data.get("is_dry_run") is True
    assert "requests" in data
    assert len(data["requests"]) > 0


def test_ai_prewarm_json_dry_run() -> None:
    """Verify ai prewarm returns JSON output with dry_run=True when --json is given."""
    result = runner.invoke(app, ["ai", "prewarm", "--dry-run", "--json"])
    assert result.exit_code == 0, f"prewarm --json failed: {result.output}"
    data = json.loads(result.output)
    assert data.get("dry_run") is True
    assert "requests" in data
    assert len(data["requests"]) > 0


def test_embedding_benchmark_gateway_provider_plans_v1_embeddings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When provider is `gateway`, `ai benchmark --type embedding --dry-run` plans `qwen3-embedding:0.6b`
    on the gateway `/v1/embeddings` endpoint and no `/api/embeddings` Ollama route (#5304)."""
    monkeypatch.setenv("DEVOPS_CLI_AI_PROVIDER", "gateway")
    monkeypatch.setenv("DEVOPS_CLI_AI_GATEWAY_URL", "http://example.com:4000/v1")

    result = runner.invoke(app, ["ai", "benchmark", "--type", "embedding", "--dry-run"])

    dead_name = "devops" + "-embedding"
    assert (
        result.exit_code,
        "http://example.com:4000/v1/embeddings" in result.output,
        "qwen3-embedding:0.6b" in result.output,
        "/api/embeddings" in result.output,
        dead_name in result.output,
    ) == (0, True, True, False, False)


def _snapshot_render_files(k8s_dir: Path) -> dict[Path, str]:
    targets = (
        k8s_dir / "llm" / "gateway" / "config.yaml",
        k8s_dir / "llm" / "profiles" / "ollama-profiles.yaml",
        k8s_dir / "llm" / "profiles" / "services.yaml",
    )
    return {path: path.read_text(encoding="utf-8") for path in targets}


def test_ai_gateway_render_check_exits_1_with_diff_when_stale_and_writes_nothing(
    cli: Any, tmp_path: Path
) -> None:
    write_gateway_render_inputs(tmp_path)
    config_file = tmp_path / "llm" / "gateway" / "config.yaml"
    config_file.write_text(
        config_file.read_text(encoding="utf-8").replace(
            "      api_base:", "      weight: 100\n      api_base:"
        ),
        encoding="utf-8",
    )
    before = _snapshot_render_files(tmp_path)

    result = cli("ai", "gateway", "render", "--check", "--k8s-dir", str(tmp_path))

    assert result.exit_code == 1
    assert "--- " in result.stdout
    assert "-      weight: 100" in result.stdout
    assert _snapshot_render_files(tmp_path) == before


def test_ai_gateway_render_check_exits_0_with_no_diff_when_current(
    cli: Any, tmp_path: Path
) -> None:
    write_gateway_render_inputs(tmp_path)
    apply_result = cli("ai", "gateway", "render", "--apply", "--k8s-dir", str(tmp_path))
    assert apply_result.exit_code == 0
    before = _snapshot_render_files(tmp_path)

    result = cli("ai", "gateway", "render", "--check", "--k8s-dir", str(tmp_path))

    assert result.exit_code == 0
    assert "--- " not in result.stdout
    assert "+++ " not in result.stdout
    assert _snapshot_render_files(tmp_path) == before


def test_ai_gateway_render_check_and_apply_together_are_refused(cli: Any, tmp_path: Path) -> None:
    write_gateway_render_inputs(tmp_path)
    before = _snapshot_render_files(tmp_path)

    result = cli("ai", "gateway", "render", "--check", "--apply", "--k8s-dir", str(tmp_path))

    assert result.exit_code == 2
    assert "--check" in result.output
    assert "--apply" in result.output
    assert "mutually exclusive" in result.output
    assert _snapshot_render_files(tmp_path) == before


def test_ai_gateway_render_help_and_docs_name_check(cli: Any) -> None:
    from tests.support.paths import REPO_ROOT

    help_result = cli("ai", "gateway", "render", "--help")
    ai_doc = (REPO_ROOT / "docs" / "commands" / "ai.md").read_text(encoding="utf-8")
    section = ai_doc.partition("### `devops ai gateway render`")[2].partition("\n---\n")[0]

    assert help_result.exit_code == 0
    assert "--check" in help_result.output
    assert "--check" in section


def test_ai_gateway_render_exits_1_when_target_file_missing(cli: Any, tmp_path: Path) -> None:
    write_gateway_render_inputs(tmp_path)
    missing_config = tmp_path / "llm" / "gateway" / "config.yaml"
    missing_config.unlink()

    result = cli(
        "ai",
        "gateway",
        "render",
        "--check",
        "--config",
        str(missing_config),
        "--profiles",
        str(tmp_path / "llm" / "profiles" / "ollama-profiles.yaml"),
        "--services",
        str(tmp_path / "llm" / "profiles" / "services.yaml"),
        "--thresholds",
        str(tmp_path / "llm" / "gpu-thresholds.yaml"),
        "--tier-templates",
        str(tmp_path / "llm" / "tier-templates.yaml"),
    )

    assert result.exit_code == 1
    assert "Gateway config file not found:" in result.output
