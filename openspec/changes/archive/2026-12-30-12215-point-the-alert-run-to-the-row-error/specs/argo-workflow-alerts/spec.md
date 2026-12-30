## ADDED Requirements

### Requirement: The failed run alert names the query of a row error
The description of `ArgoWorkflowFailed` SHALL hold the Loki query of the error of a failed row of `roadmap-sweep` or `roadmap-metrics`, because the pod log does not hold it. The rule expression, `for` duration and severity SHALL stay unchanged.

#### Scenario: A failed run
- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool cases of a failed template
- **THEN** the description of the alert holds the query
