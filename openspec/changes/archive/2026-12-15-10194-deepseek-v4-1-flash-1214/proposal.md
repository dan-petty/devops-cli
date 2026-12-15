# Proposal: #10194

## Why

The DeepSeek V4.1 Flash dated snapshot moved from `deepseek-v4.1-flash-1017` to `deepseek-v4.1-flash-1214` (#10194). The runtime defaults, hosted model registry, built-in hosted prices, cluster ConfigMaps, active documentation, living specs, and test suite must name `deepseek-v4.1-flash-1214` so calls route and price against the current gateway group.

## What Changes

- Replace `deepseek-v4.1-flash-1017` with `deepseek-v4.1-flash-1214` in `src/devops_cli/config/constants.py`, `src/devops_cli/config/defaults.py`, `src/devops_cli/ai/spend/pricing.py`, and `src/devops_cli/ai/jev.py`.
- Replace `openrouter/deepseek/deepseek-v4.1-flash-1017` with `openrouter/deepseek/deepseek-v4.1-flash-1214` in `k8s/devops/configmap.yaml` and `k8s/devops/configmap-sandbox.yaml`.
- Update active documentation (`SECURITY.md`, `docs/CLUSTER.md`, `docs/CONFIGURATION.md`, `docs/ROADMAP_WORKFLOW.md`, `k8s/README.md`) and living OpenSpec specifications under `openspec/specs/`.
- Update affected unit tests and Prometheus/dashboard test fixtures. Historical records (`CHANGELOG.md`, `openspec/changes/archive/`, `docs/adr/0019-*`, and dated incident comments) stay unchanged.
- This change fits in one pull request. Because the living specifications under `openspec/specs/` are updated directly in place with the new snapshot name without adding or removing requirements, `skip_specs: true` is set.

## Capabilities

- `ai-gateway-routing`, `ai-spend-pricing`, `gateway-no-first-token-alert`, `openrouter-spend-reconcile`, and `roadmap-service-deployment` updated to reference `deepseek-v4.1-flash-1214`.

## Impact

Cluster jobs, gateway pricing lookups, and OpenRouter reconciliation use `deepseek-v4.1-flash-1214` after rollout alongside the matching LiteLLM gateway update in `dan-petty/homelab#1511`.

## Feasibility

Confirmed with `rg -c "deepseek-v4\.1-flash-1017"` across the repository and validated with `uv run pytest` (722 unit/doc/config tests and 378 Prometheus/invariant tests), `ruff`, and `mypy`.

## Existing Tool Considered

LiteLLM and OpenRouter own model routing and provider selection. No internal code is added or deleted; this change updates the pinned model identifier in existing tables and manifests.
