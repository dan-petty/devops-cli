# Proposal

## Why

The warning alert `RoadmapServiceGitHubWritesHigh` fired on 2026-12-19 after the roadmap Service sent 307 GitHub writes in the last hour (#10776). The rule fires above 300 REST writes of the Service and the stage Jobs in 1 hour (`k8s/devops/monitoring/prometheus-rules-values.yaml:439-451`), and an absolute write count follows the work load: the owner probe of 2026-12-16 in the merged plan of #10065 (closed) recorded up to 310 own deliveries an hour in 7 days, with a ratio of own deliveries to writes of p50 1.13. A `promtool test rules` probe of the current rule fires the 307-write series with the summary `The roadmap Service sent 307 GitHub writes in the last hour`.

Cause: the threshold of 300 GitHub writes in one hour lies below the write count of a normal busy hour of the roadmap Service (307 writes in the incident of 2026-12-19), so ordinary work load fires the alert. The change raises the threshold above that normal peak.

## What Changes

- Raise the threshold of the rule `RoadmapServiceGitHubWritesHigh` in `k8s/devops/monitoring/prometheus-rules-values.yaml` from 300 to 600 `POST`, `PUT`, `PATCH` and `DELETE` REST requests in 1 hour, change its description to "more than 600", and change the comment above `RoadmapServiceSelfDeliveriesHigh` that names the write threshold from 300 to 600. The rule is a manifest and the alert it raises is observable, so the change carries a spec delta.
- Update `tests/fixtures/prometheus_rules/roadmap_service_activity_tests.yaml`: the firing cases of the rule (POST and PATCH of the Service, the stage Jobs, the write stream that starts in the hour) rise above 600 writes, the series with no `method` label rises to 660 requests, the 360-write case becomes a quiet case, and a quiet case of 307 writes in one hour (the count of the incident) is added. The 240-write quiet case stays.
- Update the `RoadmapServiceGitHubWritesHigh` rows of the Alerting tables in `docs/CLUSTER.md` and `k8s/README.md` to 600 writes, and state in `docs/CLUSTER.md` that the shared hourly request window (`service.github_requests_per_hour`, 500 by default) admits at most that many requests of the Service and the cluster Jobs in an hour, so the rule fires only when that budget is above 600.
- Update the `roadmap-service-alerts` requirement "A burst of writes or of own deliveries warns" and its scenarios.

Keep the alert name, its group `roadmap-service-activity`, the write expression, `for: 0m`, the labels, the summary `{{ printf "%.0f" $value }}`, the runbook action and the rule `RoadmapServiceSelfDeliveriesHigh`. No change under `src/`, no dependency, API or message change.

Fits one pull request.

## Capabilities

### New Capabilities

### Modified Capabilities

- `roadmap-service-alerts`: the `RoadmapServiceGitHubWritesHigh` threshold of the requirement "A burst of writes or of own deliveries warns" changes from 300 to 600 REST writes in 1 hour, with its scenarios.

## Impact

- `k8s/devops/monitoring/prometheus-rules-values.yaml`: the threshold and description of `RoadmapServiceGitHubWritesHigh`, and the comment above `RoadmapServiceSelfDeliveriesHigh`.
- `tests/fixtures/prometheus_rules/roadmap_service_activity_tests.yaml`.
- `docs/CLUSTER.md` and `k8s/README.md` (Alerting table rows).
- `openspec/specs/roadmap-service-alerts/spec.md` through this change delta.

## Feasibility

**Premise verdict:** holds

Confirmed against the source of this checkout at `origin/main` and `promtool, version 3.17.0` (`promtool --version`).

- The rule `RoadmapServiceGitHubWritesHigh` is at `k8s/devops/monitoring/prometheus-rules-values.yaml:439-451` with the threshold `) > 300`, `for: 0m`, and the description `The roadmap Service sent more than 300 GitHub writes, such as comments, labels and issue edits, in one hour (docs/CLUSTER.md, Roadmap service).`. The comment above `RoadmapServiceSelfDeliveriesHigh` at line 458 names the same threshold (`above 300 writes an hour`).
- No merged change names the alert: the archive has no change that edits this threshold after the method matcher of #2574 (closed), and no active change in `openspec/changes/` (10170, 10593, 10668, 7497) has a delta requirement `A burst of writes or of own deliveries warns`. Alertmanager reported the alert as not firing when this run started, and the rule that raised it is unchanged in the tree.
- A probe with `promtool test rules` on the group `roadmap-service-activity` shows the behavior: the series of 307 writes in an hour (interval 1m, POST `0+5x90` for `row="refine"` and POST `_x60 0+7x1` for `row="intake"`) fires the current rule at 90m with the summary `The roadmap Service sent 307 GitHub writes in the last hour`, and stays quiet with `) > 600`. Under `) > 600`, POST `0+7x90` with PATCH `0+4x90` fires with summary 660, Service POST `0+6x90` with stage POST `0+6x90` fires with summary 720, the stream `_x12 550+10x11` fires at 115m with summary 660, and a series with no `method` label of `0+11x90` stays quiet.
- The owner probe of 2026-12-16 in the merged plan of #10065 (closed) (`openspec/changes/archive/2026-12-16-10065-warning-alert-roadmapserviceselfdeliverieshigh/design.md:106-110`) records own deliveries above 150 in 49 of 168 hours, maximum 310 an hour, ratio of own deliveries to writes p50 1.13, p95 1.97, and states that an absolute count follows the work load. This planning checkout has no Prometheus credential, so that probe was not repeated here; the 307 writes of 2026-12-19 come from the alert text of #10776.
- The default hourly request budget is 500 (`DEFAULT_SERVICE_GITHUB_REQUESTS_PER_HOUR` at `src/devops_cli/config/defaults.py:1391`, `docs/CONFIGURATION.md:591`). The window is shared by the Service and the cluster Jobs of the installation (`src/devops_cli/roadmap/shared_state.py:214-221`, `docs/CLUSTER.md:375`) and never holds more than its limit (`src/devops_cli/roadmap/shared_state.py:265-268`), and `devops_cli_github_requests_total` counts each paced attempt (`src/devops_cli/github/rate_limiter.py:1654-1665`). So with the default budget the counter cannot pass 600 writes in an hour and the rule fires only if the owner raises `service.github_requests_per_hour` above 600. The live cluster value is in the `dan-petty/homelab` override, which this checkout cannot read; `design.md` states this and `docs/CLUSTER.md` names it to the operator.

## Existing Tool Considered

The alternatives check of 2026-12-19 in the issue body gives verdict `none` and names no open, maintained tool that cuts the count of a Service's GitHub writes; the need is the project's own alert threshold. `promtool` 3.17.0 runs the rule unit tests of the fixture and the `pint` hook validates the rule file; both are already in the checks of the repository. The change edits one PromQL threshold line, its annotations and comment, the fixture cases, two documentation rows and one spec delta; it adds no dependency and deletes no internal code. Written cost to build, keep and fix this change: under 20 minutes and under 1,500 tokens.
