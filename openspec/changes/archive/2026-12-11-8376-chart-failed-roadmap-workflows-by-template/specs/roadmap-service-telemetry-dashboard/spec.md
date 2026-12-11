## ADDED Requirements

### Requirement: Service row charts running roadmap row pods
The `Roadmap Service` row of `k8s/devops/dashboards/roadmap-service-telemetry.json` SHALL include an instant `stat` panel `Runs in flight: running row pods by repository and row` joining `kube_pod_labels` and `kube_pod_status_phase{phase="Running"} == 1` on `pod` with `repo="all"` fallback.

#### Scenario: Running row pods query evaluates with repo fallback
- **WHEN** `uv run pytest tests/prometheus/test_dashboard_queries.py -k roadmap-service-telemetry` runs
- **THEN** running `roadmap-implement` reports `repo="example/one"`, non-running pods produce no sample, and running `roadmap-split` without repository labels reports `repo="all"`

### Requirement: Service row charts pending workflows
The `Roadmap Service` row of `k8s/devops/dashboards/roadmap-service-telemetry.json` SHALL include a `timeseries` panel `Queue: pending workflows` reading `sum(argo_workflows_gauge{phase="Pending"})`.

#### Scenario: Pending workflows query sums Pending gauge
- **WHEN** `uv run pytest tests/prometheus/test_dashboard_queries.py -k roadmap-service-telemetry` runs with `argo_workflows_gauge{phase="Pending"}` at 2 and `phase="Running"` at 1
- **THEN** `Queue: pending workflows` evaluates to 2

### Requirement: Service row charts failed roadmap workflows by template
The `Roadmap Service` row of `k8s/devops/dashboards/roadmap-service-telemetry.json` SHALL include an instant `bargauge` panel `Errors: failed roadmap workflows by WorkflowTemplate in the range` reading `sum by (name) (increase(argo_workflows_workflowtemplate_triggered_total{name=~"roadmap-.+",phase=~"Error|Failed"}[$__range])) > 0` sorted descending by value.

#### Scenario: Failed roadmap workflows query filters template name and error phases
- **WHEN** `uv run pytest tests/prometheus/test_dashboard_queries.py -k roadmap-service-telemetry` runs with `roadmap-resolve` Failed (+2), `roadmap-split` Error (+1), `roadmap-resolve` Succeeded (+5), and `rag-ingest` Failed (+3) over 2h
- **THEN** the panel evaluates to `{name="roadmap-resolve"}` = 2 and `{name="roadmap-split"}` = 1 only
