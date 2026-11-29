# Design: Loki Configured URL Resolution (#5481)

## Context

- `resolve_loki_url` resolved `explicit -> settings.loki.url -> DEFAULT_LOKI_URL` (`http://localhost:3100`).
- `devops roadmap eval grades` and `devops roadmap eval funnel` call `resolve_loki_url(loki_url)` before issuing metric queries.
- `execute_logql_query` and `k8s_logs` have a working `kubectl logs` fallback (`execute_kubectl_logql`).

## Decisions

1. **Remove `DEFAULT_LOKI_URL`**: Delete `DEFAULT_LOKI_URL` from `defaults.py` and `logql.py`, and remove the default value on `execute_loki_query(..., loki_url: str)`.
2. **Raise on unset in `resolve_loki_url`**: When both the explicit argument and `load_settings().loki.url` are empty/None, raise `KubernetesLoggingError` naming `loki.url`.
3. **Preserve `kubectl` fallback on `execute_logql_query` and `plan_k8s_logs`**:
   - Run `if dry_run or is_dry_run():` before resolving the URL in `execute_logql_query`.
   - Catch `KubernetesLoggingError` from `resolve_loki_url(loki_url)` inside `execute_logql_query` and route directly to `execute_kubectl_logql` with no HTTP dial.
   - Catch `KubernetesLoggingError` in `plan_k8s_logs` so `devops k8s logs ... --dry-run` plans `kubectl logs` when unconfigured.

## Alternatives Considered

- Opening a port-forward inside `eval grades`: rejected to keep the command stateless without managing background subprocess lifetimes.
- Keeping `DEFAULT_LOKI_URL` for tests: rejected so no production path can dial an unconfigured localhost port.
