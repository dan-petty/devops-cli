# Proposal: #4975

## Why
TEI embedding deployments in the cluster expose LiteLLM metrics with `api_provider="hosted_vllm"`, alongside the existing `ollama` embedding fallback and `ollama_chat` chat deployments. The six local-savings panels in `k8s/devops/dashboards/ai-spend.json` only select `api_provider=~"ollama_chat|ollama"` and map only `ollama` to `operation="embeddings"`, so TEI embedding traffic does not count toward local cloud savings.

## What Changes
Update the six local-savings panel queries and descriptions in `k8s/devops/dashboards/ai-spend.json`, plus matching promtool fixture queries and tests in `tests/fixtures/dashboard_queries/ai-spend.yaml` and `tests/prometheus/test_dashboard_queries.py`, so `hosted_vllm` embedding tokens map to `operation="embeddings"` and count at the existing embedding reference price (`qwen/qwen3-embedding-8b`).

## Capabilities
- `ai-spend-pricing`: Include `api_provider="hosted_vllm"` in local embedding savings queries and backend savings breakdowns.

## Impact
- Dashboard: `k8s/devops/dashboards/ai-spend.json` (`Local Cloud Savings in Range`, `Projected 30-Day Run Rate`, `Projected 90-Day Run Rate`, `Projected 1-Year Run Rate`, `Local savings: USD per hour`, `Local savings by backend server: USD per hour`).
- Tests: `tests/fixtures/dashboard_queries/ai-spend.yaml` and `tests/prometheus/test_dashboard_queries.py`.
- TEI cluster manifests and gateway routes already live in the homelab repository (`dan-petty/homelab#286`) and `#7365`.

## Feasibility
Confirmed against `k8s/devops/dashboards/ai-spend.json` (all six panels use `api_provider=~"ollama_chat|ollama"` and `label_replace(..., "operation", "embeddings", "api_provider", "ollama")`), `tests/fixtures/dashboard_queries/ai-spend.yaml`, and installed `/usr/local/bin/promtool` (`3.16.0`).

## Existing Tool Considered
Reuses the existing Grafana PromQL expressions (`label_replace`), dashboard check suite, and `promtool` test runner (`tests/prometheus/test_dashboard_queries.py`). No new code or library is needed.
