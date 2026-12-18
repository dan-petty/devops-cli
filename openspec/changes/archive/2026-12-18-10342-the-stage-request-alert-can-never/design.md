# Design

## Context

See `proposal.md` for motivation. `RoadmapStageGitHubRequestsHigh` is at `k8s/devops/monitoring/prometheus-rules-values.yaml:271`, and its right side at `:277` selects `devops_cli_service_budget_limit_requests{job="roadmap-stage"}`. `RequestWindows.__init__` sets that gauge in the process that runs the Service (`src/devops_cli/roadmap/shared_state.py:251`). Only the Service Deployment pod template has the scrape annotations (`k8s/devops/roadmap-service/deployment.yaml:43-46`); `grep -rn "prometheus.io/scrape" k8s/devops` prints only that line. The stage WorkflowTemplate `k8s/devops/workflowtemplate-stage.yaml` has no scrape annotation. The rule group comment at `k8s/devops/monitoring/prometheus-rules-values.yaml:60-65` states that annotation autodiscovery scrapes the Service with `job="roadmap-service"`. The promtool fixture supplies the limit as `devops_cli_service_budget_limit_requests{job="roadmap-stage", instance="roadmap-stage"}` at `tests/fixtures/prometheus_rules/roadmap_service_tests.yaml:624`, `:640` and `:667`, so the cases pass although live Prometheus has no such series.

## Goals / Non-Goals

**Goals:**
- Make `RoadmapStageGitHubRequestsHigh` compare the stage Job requests with the shared budget series that Prometheus serves: `devops_cli_service_budget_limit_requests{job="roadmap-service"}`.
- Make the promtool fixture match the live label of that series.
- Make the spec delta and the `docs/CLUSTER.md` alert row name the Service limit series.

**Non-Goals:**
- Add a scrape to stage Job pods.
- Change the left side, the 0.9 threshold, the labels, the annotations or the `for` duration of the alert.
- Change the Service budget ratio rule or a dashboard.
- Change any code under `src/`.

## Decisions

1. **Read the Service limit series.** Change the right side of `RoadmapStageGitHubRequestsHigh` to `0.9 * max(devops_cli_service_budget_limit_requests{job="roadmap-service"})`. The Service sets the gauge to `service.github_requests_per_hour` at `src/devops_cli/roadmap/shared_state.py:251`. A stage Job reports the same shared limit through `install_shared_windows` (`src/devops_cli/roadmap/stage/stage_job_phases.py:576`), so the value is the same, and only the Service pod has the scrape. `max(...)` reads one value when the Service runs more than one replica. The left side keeps `sum by (instance)` over `job="roadmap-stage"`, so each stage Job is compared with the same shared budget.
2. **Update the fixture to the live label.** Replace the three limit series with `devops_cli_service_budget_limit_requests{job="roadmap-service"}`. The `max(...)` drops the `instance` label, so the fixture needs no `instance` label on the limit series. The cases below 90% stay quiet and the case above 90% fires.
3. **Update the rule comment, the spec delta and the alert row.** The comment above the rule at `k8s/devops/monitoring/prometheus-rules-values.yaml:268-270` says a stage pod reports the budget. Change it to say the Service reports `service.github_requests_per_hour` in `devops_cli_service_budget_limit_requests{job="roadmap-service"}`. The requirement "The rules read the series of the stage Jobs" in `openspec/specs/roadmap-stage/job/spec.md:227` changes with MODIFIED to name the series. The row at `docs/CLUSTER.md:165` changes to name the series and the Service.

## Rejected alternatives

- **Add a scrape annotation to the stage Job pods.** Rejected: `grep -rn "prometheus.io/scrape" k8s/devops` prints only `k8s/devops/roadmap-service/deployment.yaml:43`, and `k8s/devops/workflowtemplate-stage.yaml` has no scrape annotation. Stage Jobs are short-lived pods; a new scrape adds monitoring configuration and duplicate limit series for a value that the Service already exposes.
- **Add a recording rule that joins the stage requests with the Service limit.** Rejected: a direct comparison with the Service series at `k8s/devops/monitoring/prometheus-rules-values.yaml:277` is sufficient. A new recorded series adds state without a second consumer. The existing recording rule `service:devops_cli_service_budget_requests_per_limit:ratio` (`k8s/devops/monitoring/prometheus-rules-values.yaml:47-51`) excludes the stage Job readings, so the stage alert cannot read it.
- **Leave the fixture with a `job="roadmap-stage"` limit series.** Rejected: the fixture would keep passing while the live alert stays empty. The three series at `tests/fixtures/prometheus_rules/roadmap_service_tests.yaml:624`, `:640` and `:667` must match the live label.

## Risks / Trade-offs

- A Service that is down reports no limit series, so the comparison is empty while the Service is down. The rule group comment at `k8s/devops/monitoring/prometheus-rules-values.yaml:254-255` already records that `RoadmapServiceUnavailable` covers a Service that is down.
- The Service reads `service.github_requests_per_hour` at its start. After a change of the setting, the alert uses the new budget only when the Service starts again. Task 2.1 puts this in the alert row.
- The `promql/series` warning for the intermittent stage request counter stays after this change.
- The live `promql/series` check of pint needs the Prometheus server. The offline pint hook checks the rule form only. The post-merge check in `tasks.md` runs the live query.

## Open Questions

None.
