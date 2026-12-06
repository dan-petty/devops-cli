## ADDED Requirements

### Requirement: Telemetry docs keep instance-id rule without stale Job list
`DocGenerator.generate_telemetry_docs()` SHALL state that pods which run at the same time need different `service.instance.id` values and name `OTEL_RESOURCE_ATTRIBUTES` in manifests under `k8s/devops/` as where each value is configured, and SHALL NOT contain `Both CronJob templates`, `cronjob`, or `devops-cli-job`.

#### Scenario: Rendered telemetry docs obey rule and drop stale list
- **WHEN** `DocGenerator.generate_telemetry_docs()` runs and `docs/TELEMETRY.md` is generated from it
- **THEN** the rendered text states the concurrency rule, names `OTEL_RESOURCE_ATTRIBUTES` and `k8s/devops/`, contains neither `Both CronJob templates`, `cronjob`, nor `devops-cli-job`, and passes `uv run devops docs check`
