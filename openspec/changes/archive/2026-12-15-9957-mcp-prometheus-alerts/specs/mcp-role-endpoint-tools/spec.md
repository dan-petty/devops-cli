## ADDED Requirements

### Requirement: The planning role gives active firing Prometheus alerts

The planning role server SHALL give the read-only tool `prometheus_alerts_list`. `prometheus_alerts_list` SHALL run `devops prometheus alerts list`, which queries Prometheus `/api/v1/alerts` and defaults to `--state firing` so chat clients receive only firing alerts unless another state is requested.

#### Scenario: A planning call of prometheus_alerts_list returns firing alerts
- **WHEN** a client calls `prometheus_alerts_list` on the planning role endpoint with no arguments
- **THEN** the tool dispatches `prometheus alerts list` with `--state firing` and returns the firing alerts

#### Scenario: Command defaults to firing alerts and filters out pending alerts
- **WHEN** Prometheus `/api/v1/alerts` returns both a `firing` alert and a `pending` alert and `devops prometheus alerts list` runs with default options
- **THEN** the output includes the firing alert and omits the pending alert
