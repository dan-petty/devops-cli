## ADDED Requirements

### Requirement: Job grade gauge panels in Roadmap Job Success row
The `Roadmap Job Success` row of `k8s/devops/dashboards/roadmap-service-telemetry.json` SHALL contain one panel for each of the six recorded series grouped by `roadmap_job` and `repo` (filtered with `repo=~"$repo"`): `devops_cli:job_point_grade:grade7d`, `devops_cli:job_success_ratio:ratio7d`, `devops_cli:job_attempts:sum7d`, `devops_cli:job_first_pass_ratio:ratio7d`, `devops_cli:job_infra_share:ratio7d`, and `devops_cli:job_tokens_per_success:ratio7d`.

#### Scenario: Dashboard lint and promtool panel query cases pass
- **WHEN** `uv run devops grafana dashboards lint k8s/devops/dashboards` and `uv run pytest tests/prometheus/test_dashboard_queries.py -k roadmap-service-telemetry` run
- **THEN** dashboard linting exits 0 with zero errors or warnings
- **AND** every panel query in `tests/fixtures/dashboard_queries/roadmap-service-telemetry.yaml` evaluates to its expected `(roadmap_job, repo)` sample
