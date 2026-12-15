# roadmap-service-telemetry-dashboard Specification

## Purpose
Provides telemetry for the background Roadmap Service: service rounds, queue depth, GitHub budgets, retry seconds, webhook delivery outcomes, alternatives checks, and job execution grades.

## Requirements

### Requirement: The roadmap service telemetry dashboard charts service state and job success
The dashboard `k8s/devops/dashboards/roadmap-service-telemetry.json` SHALL exist with uid `devops-roadmap-service-telemetry` and title `Roadmap Service Telemetry`. It SHALL contain rows for "Roadmap Service", "Alternatives Check", and "Roadmap Job Success". It SHALL define a `$repo` template variable to filter telemetry by service repository.

#### Scenario: The dashboard is loaded
- **WHEN** `uv run pre-commit run check-jsonschema --all-files --hook-stage manual` runs
- **THEN** its uid is `devops-roadmap-service-telemetry`
- **AND** it contains rows "Roadmap Service", "Alternatives Check", and "Roadmap Job Success"
- **AND** it defines top-level links pointing to `devops-cli-telemetry` and `devops-ai-rag`
- **AND** it defines a template variable `repo`

### Requirement: The Service row charts the deferred counters
The `Roadmap Service` row of `k8s/devops/dashboards/roadmap-service-telemetry.json` SHALL chart `devops_cli_service_implement_jobs_total`, `devops_cli_service_implement_repair_rounds_total`, `devops_cli_service_implement_tokens_total`, and `devops_cli_service_implement_consecutive_failures`, leaving `deferred_metrics` empty and excluding `CONST_SERVICE_METRIC_JOB_SECONDS` (superseded by `devops_cli_roadmap_row_seconds`) in `test_cli_dashboard_service_row_reads_each_series_of_the_service`.

#### Scenario: Deferred service counters are charted
- **WHEN** `uv run pytest tests/grafana/test_grafana_dashboards.py -k test_cli_dashboard_service_row_reads_each_series_of_the_service` runs
- **THEN** `queried == declared` holds with `CONST_SERVICE_METRIC_JOB_SECONDS` excluded as superseded

### Requirement: Timing panel reads row-seconds histogram
The timing panel query in `k8s/devops/dashboards/roadmap-service-telemetry.json` SHALL read the `devops_cli_roadmap_row_seconds` histogram grouped by `repo` and `row`, selecting `job=~"$job"` and `repo=~"$repo"`.

#### Scenario: A finished row pod
- **WHEN** `promtool test rules` evaluates the timing panel query against a `devops_cli_roadmap_row_seconds` histogram sample with sum 90 and count 1 for a `roadmap-refine` row pod
- **THEN** the query returns 90 seconds for that repository and row

### Requirement: Shared recording rules keep their selector
The three shared recording rules in `k8s/devops/monitoring/prometheus-rules-values.yaml` MUST keep their `job=~"roadmap-service|roadmap-.+"` selector and recorded series names, and the budget used ratio MUST also select `job!~"roadmap-stage|roadmap-implement|roadmap-fix-checks|roadmap-fix-conflict"`. `RoadmapServiceJobsFailing` MUST keep its alert name, labels, and threshold.

#### Scenario: A row pod feeds the shared recording rule and alert
- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs `promtool test rules` with a `roadmap-refine` row pod series
- **THEN** `repo_lane_row:devops_cli_service_jobs_total:increase1h` is produced and `RoadmapServiceJobsFailing` fires with its expected labels and threshold

#### Scenario: A Job reading stays out of the ratio
- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs `promtool test rules` with a `roadmap-service` spent count of 250 of a limit of 500 and spent counts of 450, 400, 350 and 300 for the jobs `roadmap-stage`, `roadmap-implement`, `roadmap-fix-checks` and `roadmap-fix-conflict`, each of a limit of 500
- **THEN** `service:devops_cli_service_budget_requests_per_limit:ratio` is 0.5, the reading of the Service alone

### Requirement: Job grade gauge panels in Roadmap Job Success row
The `Roadmap Job Success` row of `k8s/devops/dashboards/roadmap-service-telemetry.json` SHALL contain one panel for each of the six recorded series grouped by `roadmap_job` and `repo` (filtered with `repo=~"$repo"`): `devops_cli:job_point_grade:grade7d`, `devops_cli:job_success_ratio:ratio7d`, `devops_cli:job_attempts:sum7d`, `devops_cli:job_first_pass_ratio:ratio7d`, `devops_cli:job_infra_share:ratio7d`, and `devops_cli:job_tokens_per_success:ratio7d`.

#### Scenario: Dashboard lint and promtool panel query cases pass
- **WHEN** `uv run devops grafana dashboards lint k8s/devops/dashboards` and `uv run pytest tests/prometheus/test_dashboard_queries.py -k roadmap-service-telemetry` run
- **THEN** dashboard linting exits 0 with zero errors or warnings
- **AND** every panel query in `tests/fixtures/dashboard_queries/roadmap-service-telemetry.yaml` evaluates to its expected `(roadmap_job, repo)` sample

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

### Requirement: Job success row charts the soft-cap extensions
The row `Roadmap job success` of `k8s/devops/dashboards/roadmap-service-telemetry.json` SHALL contain the panels `Outcomes: soft-cap extensions (7 d)` and `Outcomes: soft-cap extension success share (7 d)`. Both SHALL read the `decision outcome` lines of the points `implement.repair_rounds`, `fix_conflict.soft_cap_rounds` and `refine.max_tries` in Loki over 7 days, grouped by `point`. The first SHALL count the lines, and the second SHALL divide the lines with the result `success` by all of them.

#### Scenario: Dashboard lint accepts the panels
- **WHEN** `uv run devops grafana dashboards lint k8s/devops/dashboards` runs
- **THEN** the command exits 0 with no error and no warning

#### Scenario: A point with outcome lines
- **WHEN** a soft-cap point wrote 4 `decision outcome` lines in 7 days and 3 have the result `success`
- **THEN** the first panel shows 4 for that point and the second shows 0.75

#### Scenario: A point with no success
- **WHEN** a soft-cap point wrote 2 `decision outcome` lines in 7 days and both have the result `failure`
- **THEN** the first panel shows 2 for that point and the second shows 0, not a missing bar

### Requirement: The webhook delivery panels filter only labels the metric carries

Panels 46 and 61 of `k8s/devops/dashboards/roadmap-service-telemetry.json` SHALL select `devops_cli_service_webhook_deliveries_total` with no `repo` matcher, and SHALL keep the `repo` matcher on `devops_cli_service_jobs_total`.

#### Scenario: The webhook cases match the changed panel expressions

- **WHEN** `uv run pytest tests/prometheus/test_dashboard_queries.py` runs with the new cases of panel 61 target B and panel 46 targets A, B and C in `tests/fixtures/dashboard_queries/roadmap-service-telemetry.yaml`, whose input series carry `provider`, `event` and `outcome` with no `repo`
- **THEN** the test passes, each case `expr` equals the query of its target, and no expected sample carries a `repo` label

#### Scenario: The live lint reports no absent label on the panels

- **WHEN** `uv run devops grafana dashboards lint --live k8s/devops/dashboards/roadmap-service-telemetry.json` runs against a Prometheus that returns `provider`, `event` and `outcome` for `devops_cli_service_webhook_deliveries_total`
- **THEN** the lint reports no finding for panels 46 and 61
