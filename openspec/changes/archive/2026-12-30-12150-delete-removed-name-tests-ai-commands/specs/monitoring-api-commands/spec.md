# Spec Delta

## REMOVED Requirements

### Requirement: Legacy Grafana command aliases are removed while retained commands work
**Reason**: It demanded that three deleted command paths exit 2. Click refuses each unknown command, so that check finds no fault of the product.
**Migration**: The requirement "The other Grafana and Prometheus commands keep their paths" keeps the behavior.

## ADDED Requirements

### Requirement: The other Grafana and Prometheus commands keep their paths

`devops grafana dashboards list`, `devops grafana dashboards sync`, `devops grafana dashboards lint`, `devops grafana search`, `devops prometheus query`, `devops prometheus query-range`, and `devops prometheus analyze` SHALL answer `--help`.

#### Scenario: Each path answers its help

- **WHEN** tests invoke `--help` on each of these monitoring paths
- **THEN** each path exits 0
