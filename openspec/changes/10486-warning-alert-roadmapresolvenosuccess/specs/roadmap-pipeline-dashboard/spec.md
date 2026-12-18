# Spec Delta

## ADDED Requirements

### Requirement: Resolve no-success alert counts a first run and first success
`RoadmapResolveNoSuccess` SHALL count a `roadmap-resolve` run series and a `roadmap-resolve` `Succeeded` series whose first sample in the last 8 hours is 1, in addition to each counter's 8-hour increase.

#### Scenario: First success in the window
- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs `promtool test rules tests/fixtures/prometheus_rules/roadmap_stewards_tests.yaml` with a `Succeeded` series whose first sample is 1 in the last 8 hours and no earlier sample, while failed runs occurred in the window
- **THEN** the `RoadmapResolveNoSuccess` alert is inactive

#### Scenario: First failed run in the window
- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs `promtool test rules tests/fixtures/prometheus_rules/roadmap_stewards_tests.yaml` with a `Failed` series whose first sample is 1 in the last 8 hours and no earlier sample, and no `Succeeded` series
- **THEN** the `RoadmapResolveNoSuccess` alert is active

### Requirement: Resolve no-success alert requires a run in the window
`RoadmapResolveNoSuccess` SHALL fire with severity `warning` when at least one `roadmap-resolve` run started in the last 8 hours and no run succeeded, and MUST NOT fire when no `roadmap-resolve` run started in the window.

#### Scenario: No run in the window
- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs `promtool test rules tests/fixtures/prometheus_rules/roadmap_stewards_tests.yaml` with no `roadmap-resolve` series in the last 8 hours
- **THEN** the `RoadmapResolveNoSuccess` alert is inactive

#### Scenario: Failed runs in the window
- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs `promtool test rules tests/fixtures/prometheus_rules/roadmap_stewards_tests.yaml` with one or more `roadmap-resolve` failed runs in the last 8 hours and no `Succeeded` series
- **THEN** the `RoadmapResolveNoSuccess` alert is active

### Requirement: Resolve no-success rule file passes kubeconform
The changed `k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL pass the kubeconform check.

#### Scenario: Kubeconform check
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files` runs
- **THEN** the kubeconform check passes for `k8s/devops/monitoring/prometheus-rules-values.yaml`
