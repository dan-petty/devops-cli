# Reconcile Daily Gateway and OpenRouter Spend

## Why

Streamed OpenRouter calls on the LiteLLM gateway are priced from fixed `model_info` rates rather than billed `usage.cost`, causing gateway counters (`litellm_spend_metric_total{api_provider="openrouter"}`) to drift from OpenRouter's actual daily bill (#6165).

## What Changes

- Add `src/devops_cli/ai/spend/openrouter_reconcile.py` to query Prometheus for the day's `sum(increase(litellm_spend_metric_total{api_provider="openrouter"}[1d]))` at `00:00:00Z` of the next day (retrying refused connections via `PrometheusClient` / `SERVICE_READ_RETRY`), fetch the OpenRouter activity endpoint (`GET https://openrouter.ai/api/v1/activity?date=<day>`) using `DEVOPS_CLI_OPENROUTER_API_KEY`, and compare totals against a 5% tolerance.
- Register `ai spend reconcile-openrouter` (shared `ai cost` / `ai spend` CLI group in `src/devops_cli/commands/ai_cost.py`) exiting 1 when the difference exceeds tolerance and 0 otherwise, with `@dry_run_class("request-plan")` support.
- Add `devops/openrouter-activity` to `CLUSTER_SECRETS` and `OPTIONAL_FEATURE_SECRETS` in `src/devops_cli/k8s/cluster_secrets.py`, adopting `DEVOPS_CLI_OPENROUTER_API_KEY` from `llm/llm-gateway-secrets` (`openrouter-api-key`).
- Add `k8s/devops/cronjob-openrouter-reconcile.yaml`, `k8s/devops/networkpolicy-openrouter-reconcile.yaml`, register both in `k8s/devops/kustomization.yaml`, `PRODUCT_MANIFESTS_BY_STACK["devops"]`, and `tests/gate/k8s_checks/telemetry_resource.py`, and add a failure alert rule in `k8s/devops/monitoring/prometheus-rules-values.yaml` with promtool tests and `k8s/README.md` entries.

## Capabilities

### New Capabilities

- `openrouter-spend-reconcile`: Daily reconciliation of gateway OpenRouter Prometheus spend against OpenRouter Activity API totals, CronJob, Secret, NetworkPolicy egress rule, and failure alert.

## Impact

- `src/devops_cli/ai/spend/openrouter_reconcile.py`
- `src/devops_cli/commands/ai_cost.py`
- `src/devops_cli/commands/k8s/stack_lifecycle.py`
- `src/devops_cli/k8s/cluster_secrets.py`
- `k8s/devops/cronjob-openrouter-reconcile.yaml`
- `k8s/devops/networkpolicy-openrouter-reconcile.yaml`
- `k8s/devops/kustomization.yaml`
- `k8s/devops/monitoring/prometheus-rules-values.yaml`
- `k8s/README.md`
- `tests/`
