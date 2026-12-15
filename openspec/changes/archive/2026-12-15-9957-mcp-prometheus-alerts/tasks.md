## 1. Implementation

- [x] 1.1 Add `PrometheusClient.alerts()` and `plan_prometheus_alerts()`.
- [x] 1.2 Add `devops prometheus alerts list` with `--state` (`firing`, `pending`, `all`) and `--dry-run`.
- [x] 1.3 Expose `prometheus_alerts_list` in `CONST_MCP_EXPOSURE_TABLE` and `TOOLS` for the planning role.

## 2. Verification

- [x] 2.1 Regenerate docs and update MCP tool listing snapshot.
- [x] 2.2 Add CLI and planning-role MCP tests and verify the planning tool cost limit (#9767).
- [x] 2.3 Run `pytest`, `mypy`, `ruff`, `bandit`, `devops docs check`, and `devops test fail-to-pass --base origin/main`.
