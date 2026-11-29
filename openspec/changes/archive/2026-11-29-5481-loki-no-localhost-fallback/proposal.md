# Remove Localhost Fallback from Loki URL Resolution

## Why

`resolve_loki_url` (`src/devops_cli/k8s/logql.py`) currently falls back to `DEFAULT_LOKI_URL` (`http://localhost:3100`), causing `devops roadmap eval grades` and other Loki callers to dial an unconfigured localhost socket and fail with connection refused instead of stopping early or using the kubectl fallback.

## What Changes

- Remove `DEFAULT_LOKI_URL` from `src/devops_cli/config/defaults.py` and `src/devops_cli/k8s/logql.py`.
- Require `loki_url` explicitly on `execute_loki_query` with no default value.
- Raise `KubernetesLoggingError` naming `loki.url` in `resolve_loki_url` when neither explicit `loki_url` nor `loki.url` is set.
- Skip Loki HTTP requests and use `execute_kubectl_logql` in `execute_logql_query` (and fall through to `kubectl logs` in `plan_k8s_logs`) when no URL is configured.
- Update Loki help strings and generated CLI/config docs so they no longer advertise `http://localhost:3100`.

## Capabilities

### Modified Capabilities

- `roadmap-job-grades`: `eval grades` stops before any HTTP request with an error naming `loki.url` when no Loki URL is configured.
- `k8s-logs`: Unconfigured `k8s_logs` and `execute_logql_query` skip HTTP and fall back to `kubectl logs` without dialing `localhost:3100`.

## Impact

- `src/devops_cli/config/defaults.py`
- `src/devops_cli/k8s/logql.py`
- `src/devops_cli/k8s/cluster_plans.py`
- `src/devops_cli/commands/k8s/cluster_context.py`
- `src/devops_cli/config/settings.py`
- `src/devops_cli/lang/en/help.py`
- `docs/CONFIGURATION.md`, `docs/ENV_VARS.md`, `docs/commands/k8s.md`, `docs/commands/roadmap.md`
- `tests/k8s/test_loki_url_setting.py`, `tests/commands/test_roadmap_eval_grades.py`, `tests/ai/mcp/test_k8s_logql.py`
