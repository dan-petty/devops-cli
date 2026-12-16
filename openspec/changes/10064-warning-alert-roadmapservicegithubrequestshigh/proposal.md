# Proposal: warning alert RoadmapServiceGitHubRequestsHigh (#10064)

## Why

The warning alert `RoadmapServiceGitHubRequestsHigh` fired for 25 minutes on 2026-12-14, 3 minutes after the release v0.357.0 of the Service. The alert reads the recorded ratio `service:devops_cli_service_budget_requests_per_limit:ratio`, and the recording rule adds each side of the division (`k8s/devops/monitoring/prometheus-rules-values.yaml:47-51`). The spent gauge comes over OTLP and the limit gauge from the scrape of the pod, so their `instance` labels differ: each side is a different set of series. During a rollout the spent series of the stopped pod stays while its limit series is gone, so the two sums count different numbers of series and give a ratio above the shared ratio. Two spent series of 400 with one limit series of 500 give 1.6 instead of 0.8.

## What Changes

- Change the expression of the recording rule `service:devops_cli_service_budget_requests_per_limit:ratio` of the group `roadmap-service-recording` in `k8s/devops/monitoring/prometheus-rules-values.yaml` so that it reduces each gauge with `max` across the matching series before the division, as the dashboard panel does (`k8s/devops/dashboards/devops-cli.json:459`). Correct the comment of the rule and the comment of the alert, which name the sum.
- Add the promtool case that the issue names to `tests/fixtures/prometheus_rules/roadmap_service_recording_tests.yaml`: two `roadmap-service` spent series of 400 on different instances and one `roadmap-service` limit series of 500 record 0.8, not the 1.6 that the sum gives. Update the comment of the file, which names the ratio.
- Correct the requirement `The shared row work series have a recording group` of `product-monitoring-content`, whose scenario names the sum, and add the requirement that the budget used ratio reduces each gauge with `max`.

The alert `RoadmapServiceGitHubRequestsHigh` keeps its expression, its 90% threshold and its `for: 0m`, and it keeps reading the recorded series. Its requirement and its promtool cases already cover the ratio at 0.8 (quiet) and at 0.95 (fires with the warning severity), so the delta of `roadmap-service-alerts` is empty. The recorded series keeps its name and its labels. A manifest is observable, so the change carries a spec delta.

## Capabilities

### New Capabilities

### Modified Capabilities

- `product-monitoring-content`: the recording group requirement says the budget used ratio divides the `max` of each gauge and not the sum of each gauge, and a new requirement of the same capability states the `max` reduction with the case of a spent series that has no limit series.

## Impact

- `k8s/devops/monitoring/prometheus-rules-values.yaml`: the rule `service:devops_cli_service_budget_requests_per_limit:ratio` (`lines 44-51`) and its comment, and the comment of `RoadmapServiceGitHubRequestsHigh` (`lines 250-254`).
- `tests/fixtures/prometheus_rules/roadmap_service_recording_tests.yaml`: one new case and the header comment.
- No path under `src/`, no dependency, no command, no API, no message and no alert expression change.
- The alert `RoadmapServiceGitHubRequestsHigh` keeps reading `service:devops_cli_service_budget_requests_per_limit:ratio` with its 90% threshold, so the alert rule, its fixtures and the dashboard panel need no change.

Fits one pull request.

## Feasibility

Confirmed against the source and a probe with promtool 3.17.0 at commit 9ec47bb04.

- The recording rule adds each side: `k8s/devops/monitoring/prometheus-rules-values.yaml:47-51` holds `sum(devops_cli_service_budget_spent_requests{...}) / sum(devops_cli_service_budget_limit_requests{...})`, and its comment at line 46 says that each side is summed to one series. The comment of the alert at lines 252-254 says the same.
- The dashboard panel `Saturation: share of the Service GitHub budget used` already reduces each gauge with `max`: `k8s/devops/dashboards/devops-cli.json:459` holds `max(last_over_time(devops_cli_service_budget_spent_requests{job=~"$job"}[$__rate_interval])) / max(last_over_time(devops_cli_service_budget_limit_requests{job=~"$job"}[$__rate_interval]))`, and the case at `tests/fixtures/dashboard_queries/devops-cli.yaml:91` runs that query. So the recorded ratio and the dashboard disagree today.
- The probe ran `promtool test rules` over a rule group that held both expressions, with two `devops_cli_service_budget_spent_requests{job="roadmap-service"}` series of 400 on two different instances and one `devops_cli_service_budget_limit_requests{job="roadmap-service"}` series of 500: the `sum` expression recorded 1.6 and the `max` expression recorded 0.8, and promtool printed `SUCCESS`.
- The alert reads the recorded ratio (`k8s/devops/monitoring/prometheus-rules-values.yaml:261`) with the threshold 0.9 and `for: 0m`. Its cases `400 GitHub requests in an hour stay quiet for a limit of 500` (recorded ratio 0.8, no alert) and `1900 GitHub requests in an hour fire for a limit of 2000` (recorded ratio 0.95, the alert with the severity `warning`) already exist at `tests/fixtures/prometheus_rules/roadmap_service_tests.yaml:553-559` and `588-601`, and the requirement `A high request volume warns` of `openspec/specs/roadmap-service-alerts/spec.md:110` holds both scenarios. The two acceptance criteria of the alert need no change and no new case.
- The spent gauge leaves out the requests with status 304 (`openspec/specs/roadmap-service-limits/spec.md:314`), and the ratio divides that gauge, so the alert counts no 304 answer. No change is needed for that part of the issue.
- The two existing cases of `tests/fixtures/prometheus_rules/roadmap_service_recording_tests.yaml` keep their expected values under `max`: the case `Each recording rule produces its series and stays quiet on a series of another job` has one spent series of 400 and one limit series of 500, which gives 0.8, and the case `A Job reading does not change the Service budget ratio` has one spent series of 250 and one limit series of 500, which gives 0.5.

The premise holds: the rule sums two series sets that can differ during a rollout, and the fix is the `max` reduction of the dashboard.

## Existing Tool Considered

Prometheus with PromQL recording rules and the pinned `promtool` cover the need. The alternatives check of 2026-12-15 in #10064 records verdict `none` and found no maintained tool that measures or lowers the internal hourly request budget of the Service; the 8 searches returned the GitHub rate-limit documentation, the MDN page on conditional requests and a community discussion. This change edits one existing rule expression and one fixture, adds no code and no dependency, and deletes no internal code.
