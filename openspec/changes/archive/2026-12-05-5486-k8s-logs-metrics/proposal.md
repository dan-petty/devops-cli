# Proposal: #5486

## Why

`devops k8s logs --query` sends queries to `/loki/api/v1/query_range` and reads log streams only, so LogQL metric queries such as `count_over_time` and `quantile_over_time` fail or get rejected by the kubectl fallback. Agents cannot run Kubernetes log-metric queries (such as image pull time and event reason counts) from `devops`.

## What Changes

- Add a `--metrics` flag to `devops k8s logs`.
- Add `execute_logql_metrics_query` in `src/devops_cli/k8s/logql.py` that resolves `loki.url` / `--loki-url`, refuses missing Loki URL (no kubectl fallback) with `KubernetesLoggingError` naming `loki.url`, and calls `query_loki_metrics` against `/loki/api/v1/query` with no `limit` parameter.
- Render each returned `PrometheusQueryResult` series with its label set and value in text table format (matching `devops prometheus query`) or JSON (`--format json`).
- Update `plan_k8s_logs` (`src/devops_cli/k8s/cluster_plans.py`) for `--metrics --dry-run`.
- Document the LogQL image pull time and Kubernetes event reason count queries under `## Queries` in `docs/guidelines/kubernetes.md`.

## Capabilities

### New Capabilities

- `k8s-logs-metrics`: Execute instant LogQL metric queries via `devops k8s logs --metrics` against Loki, print series labels and values, and refuse kubectl fallback with a `loki.url` error.

## Impact

- Affected files: `src/devops_cli/k8s/logql.py`, `src/devops_cli/k8s/cluster_plans.py`, `src/devops_cli/commands/k8s/cluster_context.py`, `docs/guidelines/kubernetes.md`, regenerated command docs, and tests.
- Existing log stream behavior without `--metrics` is unchanged.

## Feasibility

Verified on `origin/main`:
- `query_loki_metrics` already exists in `src/devops_cli/k8s/logql.py:403` and returns `list[PrometheusQueryResult]`.
- `devops k8s logs` in `src/devops_cli/commands/k8s/cluster_context.py:398` already accepts `--loki-url`, `--query`, `--format`, and `--dry-run`.
- `docs/guidelines/kubernetes.md` exists and holds the `## Queries` section.

## Existing Tool Considered

Considered `grafana/loki` (already in use): Loki serves instant LogQL metric queries at `/loki/api/v1/query` and `query_loki_metrics` already parses responses into `PrometheusQueryResult`. Only the CLI flag, series formatting, and explicit kubectl fallback refusal are added.
