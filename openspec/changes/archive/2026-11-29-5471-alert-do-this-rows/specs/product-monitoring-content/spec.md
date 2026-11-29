## MODIFIED Requirements

### Requirement: A runbook row for each SLO alert
The Alerting table of `k8s/README.md` SHALL give a row for each alert of the four SLO groups, and each row SHALL render every cell of the header.

#### Scenario: Each SLO alert has a row
- **WHEN** `uv run devops ci --check --only k8s` runs
- **THEN** the command exits 0, and each alert name of the four `slo-` groups has a row that renders every column of the `Alert | Fires when | For | Severity | Do this` header

## ADDED Requirements

### Requirement: Each alert row gives a Do this step
Each row of the alert table under `## Alerting` in `k8s/README.md` and `### Alerts` in `docs/CLUSTER.md` SHALL include a `Do this` column with a non-empty action step, and every product alert rule in `k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL have a row with a non-empty `Do this` step.

#### Scenario: Every product alert rule has a non-empty Do this step
- **WHEN** `uv run devops ci test tests/prometheus/test_k8s_monitoring_alerting.py` runs
- **THEN** the command exits 0 and every alert rule in `k8s/devops/monitoring/prometheus-rules-values.yaml` and every row of `## Alerting` in `k8s/README.md` has a non-empty `Do this` step

### Requirement: A missing Do this row fails the test
The alert table check SHALL fail and name the alert rule when an alert rule has no row or has an empty `Do this` cell.

#### Scenario: An alert rule has no Do this step
- **WHEN** the alert table check runs with an alert rule missing from the tables or mapped to a row with an empty `Do this` cell
- **THEN** the check fails and the failure names that alert rule
