## Why

Chat clients on the planning MCP endpoint could not ask which alerts currently fire on the cluster: Grafana holds no local alert rules on the homelab cluster, and `devops prometheus rules list` prints all ~320 recording and alerting rules without alert state filtering (#9957).

## What Changes

- Add `PrometheusClient.alerts()` reading `/api/v1/alerts` in `src/devops_cli/prometheus/client.py` and `plan_prometheus_alerts` in `src/devops_cli/prometheus/prometheus_plans.py`.
- Add `devops prometheus alerts list` (`--state firing|pending|all`, defaulting to `firing`) in `src/devops_cli/commands/prometheus.py` with `@dry_run_class("request-plan")`.
- Expose `("prometheus", "alerts", "list")` as a read-only MCP tool in `CONST_MCP_EXPOSURE_TABLE` (`src/devops_cli/config/constants.py`) and register `prometheus_alerts_list` for the planning role in `TOOLS` (`src/devops_cli/roadmap/tools.py`).
- Update generated CLI/MCP reference docs, the MCP tool listing snapshot, and tests in `tests/commands/test_prometheus.py` and `tests/ai/mcp/test_mcp_roles.py`.

## Capabilities

### Modified Capabilities
- `mcp-role-endpoint-tools`: Publish `prometheus_alerts_list` on the planning role endpoint while staying within the planning tool list cost limit.

## Impact

- `src/devops_cli/prometheus/client.py`
- `src/devops_cli/prometheus/prometheus_plans.py`
- `src/devops_cli/commands/prometheus.py`
- `src/devops_cli/lang/en/help.py`
- `src/devops_cli/lang/en/messages.py`
- `src/devops_cli/config/constants.py`
- `src/devops_cli/roadmap/tools.py`
- `tests/commands/test_prometheus.py`
- `tests/ai/mcp/test_mcp_roles.py`
- `tests/ai/mcp/__snapshots__/test_mcp_tool_listing.ambr`
- `docs/commands/prometheus.md`, `docs/MCP_TOOLS.md`, `docs/CLI_REFERENCE.md`
