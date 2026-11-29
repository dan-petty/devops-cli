# Proposal: #5922

## Why

The request and token timeseries panels in `k8s/devops/dashboards/ai-spend.json` used `rate(...[$__rate_interval])` over sparse direct OTLP counters instead of hourly bars reading gateway counters first, and the RAG dashboard `k8s/devops/dashboards/devops-ai-rag.json` read spend only from `devops_cli_ai_spend_usd_total`. In addition, the `Ollama Slot Wait by Priority (p95)` panel had no active series in 30 days.

## What Changes

- Convert `Token Processing Rate (tokens/sec)` and `Request Rate by Model` in `k8s/devops/dashboards/ai-spend.json` to hourly bar panels (`Tokens per hour`, `Requests per hour`, `interval: "1h"`, `drawStyle: "bars"`) reading `litellm_total_tokens_metric_total` and `litellm_proxy_total_requests_metric_total` plus direct `provider!="gateway"` series.
- Remove `Ollama Slot Wait by Priority (p95)` from `k8s/devops/dashboards/ai-spend.json` and expand `Response Cache Hit Share` to 24 columns.
- Update the three spend panels in `k8s/devops/dashboards/devops-ai-rag.json` to read `litellm_spend_metric_total` plus `devops_cli_ai_spend_usd_total{provider!="gateway"}`.
- Add promtool fixture cases in `tests/fixtures/dashboard_queries/ai-spend.yaml` and `tests/fixtures/dashboard_queries/devops-ai-rag.yaml`, add panel assertions in `tests/grafana/test_grafana_dashboards.py`, and add `"devops-ai-rag.json"` to `_GATEWAY_SERIES_DASHBOARDS` in `tests/telemetry/test_telemetry_instruments.py`.

## Capabilities

### New Capabilities

- None.

### Modified Capabilities

- `gateway-caller-telemetry`: Require hourly bar request and token panels using gateway counters with 1h Min interval.
- `llm-slot-wait`: Remove the AI spend dashboard slot-wait panel requirement.

## Impact

- Both dashboards pass Grafana lint rules and `promtool test rules` across sparse, zero-start, and counter-reset series.

## Feasibility

Verified against `k8s/devops/dashboards/ai-spend.json`, `k8s/devops/dashboards/devops-ai-rag.json`, `src/devops_cli/grafana/linter.py`, and `tests/prometheus/test_dashboard_queries.py`.

## Existing Tool Considered

None found (`verdict: none` in #5922 alternatives check). The existing dashboard JSON files and PromQL test fixtures directly cover the changes.
