# Spec Delta

## ADDED Requirements

### Requirement: The BrainTaskLate text names the last start or success
The summary and the description of `BrainTaskLate` in `k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL say that the task has not started or succeeded within 26 hours.

#### Scenario: The promtool case reads the text
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs
- **THEN** the promtool case of `BrainTaskLate` holds the summary and the description that name the last start or success

### Requirement: The brain dashboard panel names the last start or success
The title and the description of the panel that shows the elapsed time of `devops_cli_brain_task_last_success_timestamp_seconds` in `k8s/devops/dashboards/project-brain.json` SHALL say that the value is the time since the last start or success.

#### Scenario: The panel text matches the gauge
- **WHEN** a task has not succeeded and the gauge holds the process start time
- **THEN** the title and the description of the panel do not claim that the value is the time since the last success
