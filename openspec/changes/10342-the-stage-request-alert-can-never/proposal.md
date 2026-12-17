# Proposal: #10342

## Why

The warning alert `RoadmapStageGitHubRequestsHigh` can never fire. It compares the GitHub requests of each stage Job with `0.9 * max(devops_cli_service_budget_limit_requests{job="roadmap-stage"})`, and Prometheus holds no series of that gauge with `job="roadmap-stage"`. The comparison is empty, so the alert never fires (#10342). The stage Jobs do send `devops_cli_github_requests_total` series with `job="roadmap-stage"`, and pint reports the rule with `promql/series` at severity `bug`.

## What Changes

- In `k8s/devops/monitoring/prometheus-rules-values.yaml`, change the right side of `RoadmapStageGitHubRequestsHigh` to `0.9 * max(devops_cli_service_budget_limit_requests{job="roadmap-service"})`, and update the comment above the rule to name the Service as the source of the shared budget.
- In `tests/fixtures/prometheus_rules/roadmap_service_tests.yaml`, update the three `RoadmapStageGitHubRequestsHigh` cases to supply the shared budget only as `devops_cli_service_budget_limit_requests{job="roadmap-service"}`, and update the case comments.
- Add a spec delta to `roadmap-stage/job` that changes the requirement "The rules read the series of the stage Jobs". The change alters an alert manifest, which is observable monitoring behavior, so the change carries a spec delta.
- Update the `RoadmapStageGitHubRequestsHigh` row in `docs/CLUSTER.md` to name `devops_cli_service_budget_limit_requests{job="roadmap-service"}` as the shared budget series and the Service as its reporter.
- Fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-stage/job`: Requirement "The rules read the series of the stage Jobs" changes so `RoadmapStageGitHubRequestsHigh` reads the shared budget from `devops_cli_service_budget_limit_requests{job="roadmap-service"}`.

## Impact

- Changed files: `k8s/devops/monitoring/prometheus-rules-values.yaml`, `tests/fixtures/prometheus_rules/roadmap_service_tests.yaml`, `docs/CLUSTER.md`, and the spec delta of `roadmap-stage/job`.
- No change under `src/`, no new dependency, no new setting, and no change to the left side, labels or annotations of the alert.

## Feasibility

**Premise verdict:** holds

- `RoadmapStageGitHubRequestsHigh` is at `k8s/devops/monitoring/prometheus-rules-values.yaml:271`, and its right side selects `devops_cli_service_budget_limit_requests{job="roadmap-stage"}` at `k8s/devops/monitoring/prometheus-rules-values.yaml:277`.
- The gauge is set in the Service process: `RequestWindows.__init__` calls `GLOBAL_METRICS.set_gauge(CONST_SERVICE_METRIC_BUDGET_LIMIT, float(limits.per_hour))` at `src/devops_cli/roadmap/shared_state.py:251`.
- `grep -rn "prometheus.io/scrape" k8s/devops` prints one line, `k8s/devops/roadmap-service/deployment.yaml:43`. The Deployment pod template sets `prometheus.io/scrape: "true"` and `prometheus.io/port: "8001"` at lines 43-46, and the rule group comment at `k8s/devops/monitoring/prometheus-rules-values.yaml:60-65` says annotation autodiscovery scrapes the Service with `job="roadmap-service"`. `k8s/devops/workflowtemplate-stage.yaml` has no scrape annotation, so a stage Job pod gives no limit series with `job="roadmap-stage"`.
- The issue reproduction steps report that live Prometheus of 2026-12-16 holds one `devops_cli_service_budget_limit_requests` job, `roadmap-service`, 885 `devops_cli_github_requests_total` series with `job="roadmap-stage"`, and a `pint_problem` finding for the rule. Those values are issue data; this checkout has no credential or access to the live Prometheus.
- `promtool test rules` on the current fixture passes with `promtool 3.17.0` (`uv run --no-sync pytest -n 0 -q tests/prometheus/test_k8s_monitoring_alerting.py -k test_promtool_accepts_every_alert_rule`), because the fixture supplies a `job="roadmap-stage"` limit series at `tests/fixtures/prometheus_rules/roadmap_service_tests.yaml:624`, `:640` and `:667`. This hides the missing live series.
- `pint 0.90.0` in offline mode does not run the live `promql/series` check; that check needs the Prometheus server, so the offline hook alone cannot prove the pint criterion of the issue. The post-merge check in `tasks.md` verifies the finding in live Prometheus.
- Live `pint_problem` of 2026-12-17 holds two kinds of `promql/series` finding for the rule: severity `bug` for the limit selector `{job="roadmap-stage"}`, which this change corrects, and severity `warning` because the `devops_cli_github_requests_total{job="roadmap-stage"}` series of the left side are only sometimes present. The warning is correct for short-lived stage Jobs, and other roadmap rules have the same kind of warning. Thus the pint criterion of the issue means no `bug` finding, not no finding.

## Existing Tool Considered

The alternatives check in the issue body (2026-12-16) records verdict none with no tool: the searches found no external tool that supplies the stage Job budget gauge or fixes this project-specific alert rule. `pint` (`pint version` prints `0.90.0`) is the open rule linter of the repository and stays the validator; the change builds no linter. `promtool` (`promtool, version 3.17.0`) is the open rule test tool of the repository and stays the test tool. The change edits the existing rule, fixture, spec and document and adds no code, so it has no build cost. Internal code deleted: none.
