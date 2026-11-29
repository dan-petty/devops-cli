# Proposal: #5932

## Why

The panel "Local savings by backend server: USD per hour" in `k8s/devops/dashboards/ai-spend.json` shows one bar per in-cluster Ollama service using `api_base`. LiteLLM emits no `api_base` label on Ollama embedding metrics, and the panel falls back to `litellm_model_name`, collapsing both embedding backends into one `qwen3-embedding:0.6b` bar. Setting `model_info.id` to the service name on each rendered Ollama embedding deployment and falling back to `model_id` in the panel keeps one bar per embedding backend.

## What Changes

- Set `model_info.id` to the service host name on each Ollama embedding deployment in `src/devops_cli/ai/gateway_render.py` and `src/devops_cli/k8s/gpu_thresholds.py`.
- Change the fallback `label_replace` in `k8s/devops/dashboards/ai-spend.json` panel "Local savings by backend server: USD per hour" from `litellm_model_name` to `model_id`.
- Add `test_embedding_model_info_id_sets_service_name_from_api_base` in `tests/ai/test_ai_gateway_render.py`, `check_local_savings_by_backend_panel_falls_back_to_model_id` in `tests/gate/k8s_checks/llm_gateway.py`, and two-backend embedding cases in `tests/fixtures/dashboard_queries/ai-spend.yaml`.

## Capabilities

### New Capabilities

- None.

### Modified Capabilities

- `ai-gateway-routing`: Name each rendered Ollama embedding deployment with `model_info.id` equal to its `api_base` service host.
- `ai-spend-pricing`: Fall back to `model_id` instead of `litellm_model_name` when an Ollama deployment counter series has no `api_base`.

## Impact

- `devops ai gateway render` sets `model_info.id` for Ollama embedding deployments; the tracked gateway config re-render remains with `dan-petty/homelab#304`.
- The Grafana panel separates embedding savings bars per `model_id` once deployments carry per-service IDs.

## Feasibility

Verified against `src/devops_cli/ai/gateway_render.py`, `src/devops_cli/k8s/gpu_thresholds.py`, `k8s/devops/dashboards/ai-spend.json`, and `tests/fixtures/dashboard_queries/ai-spend.yaml`. LiteLLM populates `model_id` from `model_info.id`.

## Existing Tool Considered

BerriAI/litellm (`in-use` per issue #5932 alternatives check). LiteLLM exposes `model_id` from `model_info.id` on `litellm_deployment_total_requests_total` and token counters; no new tool or library is added.
