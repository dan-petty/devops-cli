# Spec Delta

## ADDED Requirements

### Requirement: The BrainTaskLate text names the last start or success
The summary and the description of `BrainTaskLate` in `k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL say that the task has not started or succeeded within 26 hours.

#### Scenario: The promtool case reads the text
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs
- **THEN** the promtool case of `BrainTaskLate` holds the summary and the description that name the last start or success
