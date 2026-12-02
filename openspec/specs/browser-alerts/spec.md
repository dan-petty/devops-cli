# browser-alerts Specification

## Purpose

The Prometheus alerts over the page fetches of the roadmap Service and over the Deployment of the browser server.

## Requirements

### Requirement: The browser alerts have their own rule group
`k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL declare the rule group `browser`.

#### Scenario: The rule tests pass
- **WHEN** `uv run devops ci test tests/prometheus/test_k8s_monitoring_alerting.py` runs `promtool test rules`
- **THEN** the rule tests of the group pass

### Requirement: Fetches that get no page warn
Alert `PageTextFetchesFailing` SHALL warn when at least 5 fetches of the Service have the result `error` in an hour and they are more than half of its fetches. A page that answers with an error status MUST NOT count as a failure.

#### Scenario: Error pages
- **WHEN** most fetches of an hour have the result `404`
- **THEN** the promtool rule test shows no alert

### Requirement: A Deployment with no available replica warns
Alert `BrowserUnavailable` SHALL warn when Deployment `research/browser` wants a replica and has had none available for 15 minutes.

#### Scenario: Set to zero replicas
- **WHEN** a person sets the Deployment to 0 replicas
- **THEN** the promtool rule test shows no alert
