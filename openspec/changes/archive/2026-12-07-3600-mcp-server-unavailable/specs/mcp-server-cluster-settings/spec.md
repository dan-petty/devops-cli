## ADDED Requirements

### Requirement: An unavailable MCP server warns
Alert `McpServerUnavailable` SHALL warn when Deployment `devops/mcp-server` wants a replica and has had no available replica for 10 minutes. A Deployment set to 0 replicas MUST NOT fire it.

#### Scenario: No available replica for 10 minutes
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool unit test of the group `mcp-server`, with 1 spec replica and 0 available replicas for 10 minutes
- **THEN** the test passes: the alert fires with the severity `warning`

#### Scenario: Set to zero replicas
- **WHEN** a person sets the Deployment to 0 replicas
- **THEN** the promtool rule test shows no alert
