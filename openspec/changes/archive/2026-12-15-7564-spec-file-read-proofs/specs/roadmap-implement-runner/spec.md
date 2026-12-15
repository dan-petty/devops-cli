## MODIFIED Requirements

### Requirement: Runner telemetry service name
The runner CronJob MUST set `OTEL_SERVICE_NAME` to `roadmap-implement`, and the two dashboards that name `devops-cli-job` MUST name `roadmap-implement`.

#### Scenario: The runner reports under its own service name
- **WHEN** `uv run pre-commit run kubeconform --all-files --hook-stage manual` runs.
- **THEN** each of its containers `prepare`, `agent` and `publish` holds `OTEL_SERVICE_NAME` with the value `roadmap-implement`.
