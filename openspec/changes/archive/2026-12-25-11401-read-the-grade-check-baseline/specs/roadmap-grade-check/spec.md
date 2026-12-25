# Spec Delta

## ADDED Requirements

### Requirement: A run shows its baseline read
Each run SHALL give the number of workflows with a recorded 28-day baseline as `baselines` in its JSON line. A run that reads no baseline SHALL log one warning line that names the repository and the cause: no `prometheus.url`, or no recorded series.

#### Scenario: No address or no series
- **WHEN** the step runs with no Prometheus address, and again with a Prometheus reply that holds no series
- **THEN** each run logs one warning line with its cause, gives `"baselines":0`, and ends with `result=checked`

#### Scenario: The Workflow has the address
- **WHEN** `uv run pre-commit run argo-lint --all-files --hook-stage manual` and `uv run pre-commit run kubeconform --all-files --hook-stage manual` check WorkflowTemplate `grade-check` with `DEVOPS_CLI_PROMETHEUS_URL`
- **THEN** both commands pass
