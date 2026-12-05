## MODIFIED Requirements

### Requirement: The browser alerts have their own rule group
`k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL declare the rule group `browser`.

#### Scenario: The rule tests pass
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs `promtool test rules`
- **THEN** the rule tests of the group pass
