# Tasks

## 1. Red tests

- [x] 1.1 Add failing promtool alert cases to `tests/fixtures/prometheus_rules/roadmap_job_grades_tests.yaml` (firing and quiet for `RoadmapJobGradeDrop`, `RoadmapJobBroken`, `RoadmapJobInfraShare`, and `RoadmapJobResultsMissing`, including 29-attempt and zero-sample quiet cases) and failing panel query cases to `tests/fixtures/dashboard_queries/roadmap-service-telemetry.yaml`
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py tests/prometheus/test_dashboard_queries.py -k "test_promtool_accepts_every_alert_rule or test_no_promtool_case_evaluates_more_rounds_than_the_budget or roadmap-service-telemetry"`

## 2. Manifests and dashboards

- [x] 2.1 Add the four alerts in group `roadmap-job-grades` of `k8s/devops/monitoring/prometheus-rules-values.yaml` and add the six job grade panels to row `Roadmap Job Success` of `k8s/devops/dashboards/roadmap-service-telemetry.json`
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run devops grafana dashboards lint k8s/devops/dashboards && UV_COMPILE_BYTECODE=0 uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py tests/prometheus/test_dashboard_queries.py -k "test_promtool_accepts_every_alert_rule or test_no_promtool_case_evaluates_more_rounds_than_the_budget or roadmap-service-telemetry"`

## 3. Documents and OpenSpec

- [x] 3.1 Add the four alert rows to `k8s/README.md` (`## Alerting`) and runbook rows to `docs/CLUSTER.md` (`### Alerts`)
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest tests/prometheus/ -q && UV_COMPILE_BYTECODE=0 make lint`

## Workflow follow-up

- Pending an agent: after release and after `devops_cli:job_attempts:count1m` receives its first sample from `dan-petty/homelab#293` (earliest start: release runs and first sample arrives; latest start: 7 days after that first sample), run `uv run devops prometheus query` on `devops_cli:job_point_grade:grade7d`, `devops_cli:job_success_ratio:ratio7d`, `devops_cli:job_attempts:sum7d`, `devops_cli:job_first_pass_ratio:ratio7d`, `devops_cli:job_infra_share:ratio7d`, and `devops_cli:job_tokens_per_success:ratio7d`, and quote one value of each in a comment on `#5919`.
