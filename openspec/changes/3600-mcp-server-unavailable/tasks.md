# Tasks

## 1. The promtool unit tests (behavior)

- [x] 1.1 Write the failing test: the file `tests/fixtures/prometheus_rules/mcp_server_tests.yaml` holds three cases. The alert fires with 1 spec replica and 0 available replicas for 10 minutes. It stays quiet with 0 spec replicas. It stays quiet when a replica comes back in less than 10 minutes. Add the group `mcp-server` and the file to `RULE_GROUP_TESTS` in `tests/prometheus/test_k8s_monitoring_alerting.py`.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py`
- [x] 1.2 Add the rule group `mcp-server` with the alert `McpServerUnavailable` to `k8s/devops/monitoring/prometheus-rules-values.yaml`, after the group `browser`.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py`

## 2. The documents (documents)

- [x] 2.1 Add the Alerts table with `McpServerUnavailable` to `docs/CLUSTER.md`, section MCP server, in the form of the table of section Browser server.
  - Verification: `$ uv run devops docs check`
- [x] 2.2 Validate the change artifacts.
  - Verification: `$ uv run devops openspec validate 3600-mcp-server-unavailable --strict`

Pending an agent: after the merge, check that the key `devops_cli_alerting_rules.yml` of ConfigMap `monitoring/prometheus-server` holds `McpServerUnavailable`, and post the result as one comment on #3600.
