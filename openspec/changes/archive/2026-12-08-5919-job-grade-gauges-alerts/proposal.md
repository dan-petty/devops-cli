# Proposal: #5919

## Why

The `roadmap-job-grades` recording group in `k8s/devops/monitoring/prometheus-rules-values.yaml` computes 6h, 24h, and 7d job grade, Wilson bound, infrastructure share, and per-success resource series (#5172), while #5919 notes that no Grafana panel and no Prometheus alert consumes those series. Operators cannot view the recorded point grade, 7-day success ratio, attempts (`n`), first-pass ratio, infrastructure share, or tokens per success per `roadmap_job` and `repo` on `roadmap-service-telemetry.json`, and no alert notifies when a workflow's grade drops, hits a broken streak, loses too many attempts to infrastructure cuts, or stops emitting 1-minute result metrics.

## What Changes

- Add 6 panels reading the recorded series (by `roadmap_job` and `repo`, filtered by `$repo`) to the `Roadmap Job Success` row of `k8s/devops/dashboards/roadmap-service-telemetry.json`: point grade (`devops_cli:job_point_grade:grade7d`), 7-day success ratio (`devops_cli:job_success_ratio:ratio7d`), attempts (`devops_cli:job_attempts:sum7d`), first-pass ratio (`devops_cli:job_first_pass_ratio:ratio7d`), infrastructure share (`devops_cli:job_infra_share:ratio7d`), and tokens per success (`devops_cli:job_tokens_per_success:ratio7d`).
- Add matching panel query test cases to `tests/fixtures/dashboard_queries/roadmap-service-telemetry.yaml`.
- Append 4 alerting rules (`RoadmapJobGradeDrop`, `RoadmapJobBroken`, `RoadmapJobInfraShare`, `RoadmapJobResultsMissing`) with `severity: warning` and descriptions ending with `(docs/CLUSTER.md, Roadmap service)` after the recording rules in group `roadmap-job-grades` of `k8s/devops/monitoring/prometheus-rules-values.yaml`, adding no recording rule.
- Add one firing case and one quiet case for each of the four alerts to `tests/fixtures/prometheus_rules/roadmap_job_grades_tests.yaml`.
- Add alert rows to `## Alerting` in `k8s/README.md` and runbook rows to `### Alerts` (Roadmap service) in `docs/CLUSTER.md`.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `prometheus-job-grades`: Add the 4 job grade alerting rules after the recording rules in `roadmap-job-grades` and their promtool firing and quiet unit test cases.
- `roadmap-service-telemetry-dashboard`: Add the 6 job grade gauge panels reading the recorded series to the `Roadmap Job Success` row and their promtool dashboard query test cases.

## Impact

- Dashboards & alerts only (`k8s/devops/dashboards/roadmap-service-telemetry.json`, `k8s/devops/monitoring/prometheus-rules-values.yaml`, fixtures under `tests/fixtures/`, and docs `k8s/README.md` + `docs/CLUSTER.md`). No Python code under `src/` is added or modified.
- Fits in one pull request. Both `#6039` (`CLOSED`) and `#8886` (`status/new`, not `status/ready`) do not block or share delivery with `#5919`.

## Feasibility

Confirmed in repository files:

- `k8s/devops/monitoring/prometheus-rules-values.yaml` (lines 835-1070) holds group `roadmap-job-grades` ending after recording rules with `devops_cli:job_attempts:sum7d`, `devops_cli:job_success_wilson_upper:ratio7d`, `devops_cli:job_grade:grade7d`, `devops_cli:job_attempts:sum6h`, `devops_cli:job_successes:sum6h`, `devops_cli:job_infra_share:ratio24h`, `devops_cli:job_all_attempts:sum24h`, and reads `devops_cli:job_attempts:count1m`.
- `k8s/devops/dashboards/roadmap-service-telemetry.json` holds row `Roadmap Job Success` (`id: 55`) and template variable `$repo` (`allValue: ".*"`, `multi: true`).
- `uv run devops grafana dashboards lint k8s/devops/dashboards` ran cleanly (`0 error(s), 0 warning(s)`).

## Existing Tool Considered

Uses the repository's existing Prometheus alerting rules, `promtool test rules` (`tests/prometheus/test_k8s_monitoring_alerting.py`, `tests/prometheus/test_dashboard_queries.py`), and Grafana dashboard JSON (`devops grafana dashboards lint`) with zero Python code added.
