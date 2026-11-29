## 1. Tests First

- [x] 1.1 Update and add failing tests in `tests/k8s/test_loki_url_setting.py`, `tests/commands/test_roadmap_eval_grades.py`, and `tests/ai/mcp/test_k8s_logql.py`

## 2. Implementation

- [x] 2.1 Remove `DEFAULT_LOKI_URL` from `src/devops_cli/config/defaults.py` and `src/devops_cli/k8s/logql.py`
- [x] 2.2 Require `loki_url` on `execute_loki_query`, raise `KubernetesLoggingError` naming `loki.url` in `resolve_loki_url`, and route unconfigured `execute_logql_query` and `plan_k8s_logs` to kubectl
- [x] 2.3 Update help/setting descriptions and regenerate CLI and configuration docs

## 3. Verification

- [x] 3.1 Pass pytest on Loki, grades, and MCP LogQL suites
- [x] 3.2 Pass `devops ci --check --no-cache --only lint,format,typecheck,docs,openspec,test-tree` and `fail-to-pass --base origin/main`
