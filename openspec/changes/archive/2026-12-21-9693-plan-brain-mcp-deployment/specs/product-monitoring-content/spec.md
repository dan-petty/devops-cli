## MODIFIED Requirements

### Requirement: Project brain Prometheus alert group and runbook rows
`k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL include group `project-brain` with `BrainTaskLate`, `BrainTaskFailing`, `BrainValkeyFallback`, `BrainSyncLagHigh`, `BrainCapRefusals`, `BrainMcpDown`, `BrainBytesNearBudget`, `BrainProposalBacklog`, `BrainConflictsGrowing` and `BrainSearchDegraded`, verified by `tests/fixtures/prometheus_rules/project_brain_tests.yaml` and documented in `k8s/README.md`.

#### Scenario: Alert rules and runbook table validate cleanly
- **WHEN** `pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs
- **THEN** all alerting table, case-budget, and promtool rule checks pass for all ten project brain alerts, each new alert has a case that fires it and a case that keeps it quiet, and `k8s/README.md` holds one runbook row for each of the ten alerts

#### Scenario: One alert watches one Deployment
- **WHEN** a test reads the expression of `BrainMcpDown` and of `McpServerUnavailable`
- **THEN** the first names only Deployment `brain-mcp` and the second names only `mcp-server`
