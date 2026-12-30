# Spec Delta

## MODIFIED Requirements

### Requirement: Configured Loki URL resolution without a localhost default

`resolve_loki_url` SHALL return the explicit `loki_url` argument when set, else `loki.url`, and SHALL raise `KubernetesLoggingError` naming `loki.url` when neither is set. `execute_loki_query` SHALL declare `loki_url` without a default value. When no route is set, `execute_logql_query` SHALL use `execute_kubectl_logql` without making an HTTP request.

#### Scenario: Kubectl fallback without a Loki URL
- **WHEN** `execute_logql_query` runs with `{app="web", namespace="devops"}` and no `loki.url` setting
- **THEN** the result has source `k8s_fallback` and no HTTP request is sent
