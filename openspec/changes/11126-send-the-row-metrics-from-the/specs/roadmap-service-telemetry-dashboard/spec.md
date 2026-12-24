## MODIFIED Requirements

### Requirement: The roadmap service telemetry dashboard charts service state and job success
The dashboard `k8s/devops/dashboards/roadmap-service-telemetry.json` SHALL exist with uid `devops-roadmap-service-telemetry` and title `Roadmap Service Telemetry`. It SHALL contain rows for "Roadmap Service", "Alternatives Check", and "Roadmap Job Success". It SHALL define a `$repo` template variable to filter telemetry by service repository.

#### Scenario: The dashboard is loaded
- **WHEN** `uv run pre-commit run check-jsonschema --all-files --hook-stage manual` runs
- **THEN** its uid is `devops-roadmap-service-telemetry`
- **AND** it contains rows "Roadmap Service", "Alternatives Check", and "Roadmap Job Success"
- **AND** it defines top-level links pointing to `devops-cli-telemetry` and `devops-ai-rag`
- **AND** it defines a template variable `repo`

#### Scenario: The panels of the removed series are gone
- **WHEN** `uv run pytest tests/prometheus/test_dashboard_queries.py` runs
- **THEN** no query of the dashboard names `devops_cli_service_job_start_timestamp_seconds`, `devops_cli_service_identity_refused_total`, `devops_cli_service_halted`, `devops_cli_service_shared_state_sentinel_missing`, `devops_cli_service_clock_skew_seconds` or `devops_cli_service_round_failures_total`

#### Scenario: A later pod's reset to 0 reaches a gauge panel
- **WHEN** `uv run pytest tests/prometheus/test_dashboard_queries.py` evaluates the panel of `devops_cli_service_job_suspended` after a pod sent 1 and a later pod sent 0 for the same repository, row and class
- **THEN** the panel returns 0 for that repository, row and class

### Requirement: The Service row charts the deferred counters
The `Roadmap Service` row of `k8s/devops/dashboards/roadmap-service-telemetry.json` SHALL chart `devops_cli_service_implement_jobs_total`, `devops_cli_service_implement_repair_rounds_total`, `devops_cli_service_implement_tokens_total`, and `devops_cli_service_implement_consecutive_failures`, leaving `deferred_metrics` empty and excluding no name in `test_cli_dashboard_service_row_reads_each_series_of_the_service`.

#### Scenario: Deferred service counters are charted
- **WHEN** `uv run pytest tests/grafana/test_grafana_dashboards.py -k test_cli_dashboard_service_row_reads_each_series_of_the_service` runs
- **THEN** `queried == declared` holds with an empty list of excluded names, because `CONST_SERVICE_METRIC_JOB_SECONDS` goes with its series

### Requirement: Shared recording rules keep their selector
In `prometheus-rules-values.yaml`, the rule `repo_row_class:devops_cli_service_job_suspended:max`
SHALL select `job="roadmap-sweep"` and read the newest pod. The budget ratio rule SHALL keep
`job=~"roadmap-service|roadmap-.+"` and exclude `roadmap-stage`, `roadmap-implement`,
`roadmap-fix-checks` and `roadmap-fix-conflict`. The job rule SHALL be
`repo_row:devops_cli_service_jobs_total:increase1h` over `job=~"roadmap-sweep|roadmap-metrics"`.

#### Scenario: A row pod feeds the shared recording rule and alert
- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs `promtool test rules` with a `roadmap-sweep` row pod series
- **THEN** `repo_row:devops_cli_service_jobs_total:increase1h` is produced and `RoadmapServiceJobsFailing` fires with its expected labels and threshold

#### Scenario: A Job reading stays out of the ratio
- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs `promtool test rules` with a `roadmap-service` spent count of 250 of a limit of 500 and spent counts of 450, 400, 350 and 300 for the jobs `roadmap-stage`, `roadmap-implement`, `roadmap-fix-checks` and `roadmap-fix-conflict`, each of a limit of 500
- **THEN** `service:devops_cli_service_budget_requests_per_limit:ratio` is 0.5, the reading of the Service alone

#### Scenario: The rule names of the group
- **WHEN** `promtool check rules` runs over the recording rules of the group `roadmap-service-recording`
- **THEN** `repo_lane_row:devops_cli_service_jobs_total:increase1h` is absent and `repo_row:devops_cli_service_jobs_total:increase1h` is present, and `RoadmapServiceJobsFailing` keeps its alert name and its `for` of 30 minutes

#### Scenario: The suspended rule selects the sweep pods
- **WHEN** `promtool check rules` runs over the recording rule `repo_row_class:devops_cli_service_job_suspended:max`
- **THEN** its selector is `job="roadmap-sweep"` and its expression holds the newest-pod read
