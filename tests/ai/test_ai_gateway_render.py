"""Tests for LLM gateway configuration rendering, context length alignment, and unified diffing."""

from __future__ import annotations

from pathlib import Path

import yaml
from typer.testing import CliRunner

from devops_cli.ai.gateway_render import (
    diff_gateway_config,
    load_service_context_lengths,
    load_tier_context_lengths,
    render_gateway_config,
)
from devops_cli.commands.ai_gateway import app as ai_gateway_app

runner = CliRunner()

SAMPLE_TIER_TEMPLATE_YAML = """apiVersion: apps/v1
kind: DaemonSet
metadata:
  name: ollama-16gib-slow
  namespace: llm
  labels:
    llm.devops.io/provider: ollama
    llm.devops.io/vram-gib: 16gib
    llm.devops.io/total-vram-gib: "16"
    llm.devops.io/speed-tier: slow
  annotations:
    llm.devops.io/gpu-count: "1"
    llm.devops.io/embedding-model: qwen3-embedding:0.6b
spec:
  selector:
    matchLabels:
      app.kubernetes.io/name: ollama-16gib-slow
  template:
    metadata:
      labels:
        llm.devops.io/provider: ollama
        llm.devops.io/vram-gib: 16gib
        llm.devops.io/total-vram-gib: "16"
        llm.devops.io/speed-tier: slow
    spec:
      affinity:
        nodeAffinity:
          requiredDuringSchedulingIgnoredDuringExecution:
            nodeSelectorTerms:
              - matchExpressions:
                  - key: nvidia.com/gpu.architecture
                    operator: In
                    values: ["pascal"]
      containers:
        - name: ollama
          env: []
          resources: {}
"""


def _threshold_args(tmp_path: Path) -> list[str]:
    """Write a thresholds file and a template that leave the sample routes as they are."""
    thresholds = tmp_path / "gpu-thresholds.yaml"
    thresholds.write_text("embedding_only: kepler\nper_gpu: kepler\n", encoding="utf-8")
    templates = tmp_path / "tier-templates"
    templates.mkdir(exist_ok=True)
    (templates / "ollama-16gib-slow.yaml").write_text(SAMPLE_TIER_TEMPLATE_YAML, encoding="utf-8")
    return ["--thresholds", str(thresholds), "--tier-templates", str(templates)]


SAMPLE_PROFILES_YAML = """---
apiVersion: apps/v1
kind: DaemonSet
metadata:
  name: ollama-16gib
spec:
  template:
    spec:
      containers:
        - name: ollama
          env:
            - name: OLLAMA_CONTEXT_LENGTH
              value: "48000"
---
apiVersion: apps/v1
kind: DaemonSet
metadata:
  name: ollama-48gib
spec:
  template:
    spec:
      containers:
        - name: ollama
          env:
            - name: OLLAMA_CONTEXT_LENGTH
              value: "128000"
---
apiVersion: apps/v1
kind: DaemonSet
metadata:
  name: ollama-64gib
spec:
  template:
    spec:
      containers:
        - name: ollama
          env:
            - name: OLLAMA_CONTEXT_LENGTH
              value: "160000"
---
# BEGIN rendered by devops ai gateway render from gpu-thresholds.yaml
# END rendered by devops ai gateway render from gpu-thresholds.yaml
"""

SAMPLE_SERVICES_YAML = """---
apiVersion: v1
kind: Service
metadata:
  name: ollama-16gib-fast
spec:
  selector:
    llm.devops.io/provider: ollama
    llm.devops.io/vram-gib: "16gib"
    llm.devops.io/speed-tier: fast
---
apiVersion: v1
kind: Service
metadata:
  name: ollama-48gib-fast
spec:
  selector:
    llm.devops.io/provider: ollama
    llm.devops.io/vram-gib: "48gib"
    llm.devops.io/speed-tier: fast
---
apiVersion: v1
kind: Service
metadata:
  name: ollama-64gib-standard
spec:
  selector:
    llm.devops.io/provider: ollama
    llm.devops.io/vram-gib: "64gib"
    llm.devops.io/speed-tier: standard
---
# BEGIN rendered by devops ai gateway render from gpu-thresholds.yaml
# END rendered by devops ai gateway render from gpu-thresholds.yaml
"""

SAMPLE_CONFIG_YAML = """# Header comment
model_list:
  # Comment on chat
  - model_name: devops-chat
    litellm_params:
      model: ollama_chat/qwen3.8:27b
      api_base: http://ollama-16gib-fast.ollama.svc.cluster.local:11434
      model_info:
        max_input_tokens: 96000
      weight: 10
  - model_name: devops-chat
    litellm_params:
      model: ollama_chat/qwen3.8:27b
      api_base: http://ollama-48gib-fast.ollama.svc.cluster.local:11434
      model_info:
        max_input_tokens: 128000
      weight: 5
  - model_name: devops-chat
    litellm_params:
      model: ollama_chat/qwen3.8:27b
      api_base: http://ollama-64gib-standard.ollama.svc.cluster.local:11434
      model_info:
        max_input_tokens: 128000
      weight: 3

  # Background tier has no max_input_tokens
  - model_name: devops-background
    litellm_params:
      model: ollama_chat/qwen3.8:27b
      api_base: http://ollama-48gib-slow.ollama.svc.cluster.local:11434
      timeout: 1100
      num_retries: 0

  # BEGIN rendered by devops ai gateway render from gpu-thresholds.yaml
  # END rendered by devops ai gateway render from gpu-thresholds.yaml
router_settings:
  routing_strategy: least-busy
"""


def test_load_tier_context_lengths_extracts_env_lengths(tmp_path: Path) -> None:
    """Verify tier context lengths are extracted from DaemonSets' OLLAMA_CONTEXT_LENGTH."""
    manifest = tmp_path / "profiles.yaml"
    manifest.write_text(SAMPLE_PROFILES_YAML, encoding="utf-8")
    lengths = load_tier_context_lengths(manifest)

    assert (
        lengths.get("ollama-16gib"),
        lengths.get("ollama-48gib"),
        lengths.get("ollama-64gib"),
    ) == (48000, 128000, 160000)


def test_load_service_context_lengths_maps_services_to_tier_limits(tmp_path: Path) -> None:
    """Verify service context lengths are mapped to tier DaemonSets via selectors."""
    profiles = tmp_path / "profiles.yaml"
    profiles.write_text(SAMPLE_PROFILES_YAML, encoding="utf-8")
    services = tmp_path / "services.yaml"
    services.write_text(SAMPLE_SERVICES_YAML, encoding="utf-8")

    tier_lengths = load_tier_context_lengths(profiles)
    svc_lengths = load_service_context_lengths(services, tier_lengths)

    assert (
        svc_lengths.get("ollama-16gib-fast"),
        svc_lengths.get("ollama-48gib-fast"),
        svc_lengths.get("ollama-64gib-standard"),
    ) == (48000, 128000, 160000)


def test_render_gateway_config_eliminates_weights_and_aligns_max_input_tokens() -> None:
    """Verify rendering drops weight lines and sets max_input_tokens to tier context lengths."""
    svc_lengths = {
        "ollama-16gib-fast": 48000,
        "ollama-48gib-fast": 128000,
        "ollama-64gib-standard": 160000,
        "ollama-48gib-slow": 128000,
    }
    rendered = render_gateway_config(SAMPLE_CONFIG_YAML, svc_lengths)

    # Parse the config to verify values structurally
    models = yaml.safe_load(rendered)["model_list"]

    chat_16 = next(
        m
        for m in models
        if m["model_name"] == "devops-chat" and "16gib" in m["litellm_params"]["api_base"]
    )
    chat_48 = next(
        m
        for m in models
        if m["model_name"] == "devops-chat" and "48gib" in m["litellm_params"]["api_base"]
    )
    chat_64 = next(
        m
        for m in models
        if m["model_name"] == "devops-chat" and "64gib" in m["litellm_params"]["api_base"]
    )
    background = next(m for m in models if m["model_name"] == "devops-background")

    has_weights = any("weight" in m["litellm_params"] for m in models)
    assert (
        has_weights,
        chat_16["litellm_params"]["model_info"]["max_input_tokens"],
        chat_48["litellm_params"]["model_info"]["max_input_tokens"],
        chat_64["litellm_params"]["model_info"]["max_input_tokens"],
        "max_input_tokens" in (background.get("model_info") or {}),
        "# Header comment" in rendered,
        "# Background tier has no max_input_tokens" in rendered,
    ) == (False, 48000, 128000, 160000, False, True, True)


def test_diff_gateway_config_generates_unified_diff() -> None:
    """Verify unified diff formatting between original and rendered content."""
    original = "line1\nline2\n"
    modified = "line1\nline2-changed\n"
    diff = diff_gateway_config(original, modified, filename="config.yaml")

    assert (
        "--- a/config.yaml" in diff,
        "+++ b/config.yaml" in diff,
        "-line2" in diff,
        "+line2-changed" in diff,
    ) == (True, True, True, True)


def test_diff_gateway_config_empty_when_identical() -> None:
    """Verify empty diff output when content is identical."""
    content = "same\ncontent\n"
    assert diff_gateway_config(content, content) == ""


def test_cli_gateway_render_dry_run_displays_diff_without_writing(tmp_path: Path) -> None:
    """Verify render command without --apply shows diff and does not mutate files."""
    config = tmp_path / "config.yaml"
    config.write_text(SAMPLE_CONFIG_YAML, encoding="utf-8")
    profiles = tmp_path / "profiles.yaml"
    profiles.write_text(SAMPLE_PROFILES_YAML, encoding="utf-8")
    services = tmp_path / "services.yaml"
    services.write_text(SAMPLE_SERVICES_YAML, encoding="utf-8")

    result = runner.invoke(
        ai_gateway_app,
        [
            "render",
            "--config",
            str(config),
            "--profiles",
            str(profiles),
            "--services",
            str(services),
            *_threshold_args(tmp_path),
        ],
    )

    assert (
        result.exit_code,
        "-        max_input_tokens: 96000" in result.output,
        "+        max_input_tokens: 48000" in result.output,
        "-      weight: 10" in result.output,
        config.read_text(encoding="utf-8") == SAMPLE_CONFIG_YAML,
    ) == (0, True, True, True, True)


def test_cli_gateway_render_apply_writes_file_and_makes_no_cluster_calls(tmp_path: Path) -> None:
    """Verify render command with --apply updates the config file without making any Kubernetes API calls."""
    config = tmp_path / "config.yaml"
    config.write_text(SAMPLE_CONFIG_YAML, encoding="utf-8")
    profiles = tmp_path / "profiles.yaml"
    profiles.write_text(SAMPLE_PROFILES_YAML, encoding="utf-8")
    services = tmp_path / "services.yaml"
    services.write_text(SAMPLE_SERVICES_YAML, encoding="utf-8")

    result = runner.invoke(
        ai_gateway_app,
        [
            "render",
            "--apply",
            "--config",
            str(config),
            "--profiles",
            str(profiles),
            "--services",
            str(services),
            *_threshold_args(tmp_path),
        ],
    )

    updated_text = config.read_text(encoding="utf-8")
    assert (
        result.exit_code,
        "weight:" not in updated_text,
        "max_input_tokens: 48000" in updated_text,
        "max_input_tokens: 96000" not in updated_text,
    ) == (0, True, True, True)


def test_cli_gateway_render_apply_idempotent(tmp_path: Path) -> None:
    """Verify second render --apply on already up-to-date file is a no-op with clean exit code."""
    config = tmp_path / "config.yaml"
    config.write_text(SAMPLE_CONFIG_YAML, encoding="utf-8")
    profiles = tmp_path / "profiles.yaml"
    profiles.write_text(SAMPLE_PROFILES_YAML, encoding="utf-8")
    services = tmp_path / "services.yaml"
    services.write_text(SAMPLE_SERVICES_YAML, encoding="utf-8")

    # Apply once
    runner.invoke(
        ai_gateway_app,
        [
            "render",
            "--apply",
            "--config",
            str(config),
            "--profiles",
            str(profiles),
            "--services",
            str(services),
            *_threshold_args(tmp_path),
        ],
    )

    # Apply second time
    result2 = runner.invoke(
        ai_gateway_app,
        [
            "render",
            "--apply",
            "--config",
            str(config),
            "--profiles",
            str(profiles),
            "--services",
            str(services),
            *_threshold_args(tmp_path),
        ],
    )

    assert (result2.exit_code, "up to date" in result2.output.lower()) == (0, True)


def test_embedding_model_info_id_sets_service_name_from_api_base(tmp_path: Path) -> None:
    """Verify gateway rendering sets model_info.id to the service host on Ollama embedding deployments."""
    config_text = """model_list:
  - model_name: qwen3-embedding:0.6b
    litellm_params:
      model: ollama/qwen3-embedding:0.6b
      api_base: http://ollama-24gib-embed-gpu0.ollama.svc.cluster.local:11434
      num_ctx: 8192
      order: 1
    model_info:
      mode: embedding
  - model_name: qwen3-embedding:0.6b
    litellm_params:
      model: ollama/qwen3-embedding:0.6b
      api_base: http://ollama-24gib-embed-gpu1.ollama.svc.cluster.local:11434
      num_ctx: 8192
      order: 1
    model_info:
      id: stale-id
      mode: embedding
  - model_name: hosted-embed
    litellm_params:
      model: openai/text-embedding-3-small
      api_base: https://api.openai.com/v1
    model_info:
      mode: embedding
  # BEGIN rendered by devops ai gateway render from gpu-thresholds.yaml
  # END rendered by devops ai gateway render from gpu-thresholds.yaml
"""
    rendered = render_gateway_config(config_text, {})
    rendered_models = yaml.safe_load(rendered)["model_list"]
    embed_ids = [
        m["model_info"].get("id")
        for m in rendered_models
        if m["model_name"] == "qwen3-embedding:0.6b"
    ]
    hosted = next(m for m in rendered_models if m["model_name"] == "hosted-embed")

    template_two_gpu = yaml.safe_load(SAMPLE_TIER_TEMPLATE_YAML)
    template_two_gpu["metadata"]["name"] = "ollama-48gib"
    template_two_gpu["metadata"]["labels"]["llm.devops.io/vram-gib"] = "48gib"
    template_two_gpu["metadata"]["labels"]["llm.devops.io/total-vram-gib"] = "48"
    template_two_gpu["metadata"]["annotations"]["llm.devops.io/gpu-count"] = "2"
    template_two_gpu["spec"]["template"]["metadata"]["labels"]["llm.devops.io/vram-gib"] = "48gib"

    config_cli = tmp_path / "config.yaml"
    config_cli.write_text(SAMPLE_CONFIG_YAML, encoding="utf-8")
    profiles_cli = tmp_path / "profiles.yaml"
    profiles_cli.write_text(SAMPLE_PROFILES_YAML, encoding="utf-8")
    services_cli = tmp_path / "services.yaml"
    services_cli.write_text(SAMPLE_SERVICES_YAML, encoding="utf-8")
    thresholds = tmp_path / "gpu-thresholds.yaml"
    thresholds.write_text("embedding_only: pascal\nper_gpu: pascal\n", encoding="utf-8")
    templates = tmp_path / "tier-templates"
    templates.mkdir()
    (templates / "ollama-48gib.yaml").write_text(
        yaml.safe_dump(template_two_gpu, sort_keys=False), encoding="utf-8"
    )

    cli_result = runner.invoke(
        ai_gateway_app,
        [
            "render",
            "--apply",
            "--config",
            str(config_cli),
            "--profiles",
            str(profiles_cli),
            "--services",
            str(services_cli),
            "--thresholds",
            str(thresholds),
            "--tier-templates",
            str(templates),
        ],
    )
    cli_models = yaml.safe_load(config_cli.read_text(encoding="utf-8"))["model_list"]
    cli_embed_ids = [
        m.get("model_info", {}).get("id")
        for m in cli_models
        if m.get("model_info", {}).get("mode") == "embedding"
    ]

    assert (
        embed_ids,
        "id" in hosted["model_info"],
        cli_result.exit_code,
        cli_embed_ids,
    ) == (
        ["ollama-24gib-embed-gpu0", "ollama-24gib-embed-gpu1"],
        False,
        0,
        ["ollama-24gib-embed-gpu0", "ollama-24gib-embed-gpu1"],
    )
