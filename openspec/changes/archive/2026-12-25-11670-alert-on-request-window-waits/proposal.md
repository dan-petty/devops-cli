# Proposal: #11670

## Why
No alert tells that the roadmap jobs wait for the shared GitHub request window (`service.github_requests_per_hour`). `RoadmapServiceGitHubRequestsHigh` reads the gauge `devops_cli_service_budget_spent_requests`. The process that sends a request sets that gauge, and Prometheus scrapes only the Service, which sends no request since the rows run in pods. The last sample is from 2026-12-22 04:30 UTC. On 2026-12-25 the jobs waited up to 16,679 seconds in one hour, and no alert fired.

## What Changes
- The Service reads the shared window each minute and sets the gauge. The recorded ratio, the two dashboard panels and the start page of dan-petty/homelab have a value again.
- `RoadmapServiceGitHubRequestsHigh` reads the lost time: it fires above 900 seconds of waits in one hour, over all jobs `roadmap-.+`.
- The recorded ratio takes the maximum of each side, because each replica of the Service reads the same window.
- The histogram `devops_cli_service_budget_wait_seconds` gets the label `repo`, so a query names the repository and the row that wait.
- The counter `devops_cli_service_budget_holds_total` goes away. It has the same fault: it was 0 in each of 60 pods of 3 days. Its panel shows the waits.

The change fits one pull request.

## Capabilities
- `roadmap-service-alerts`, `roadmap-service-limits`, `roadmap-service-counters`, `product-monitoring-content`, `metric-instruments`, `github-api-metrics`, `roadmap-stage/job`.

## Impact
One read of the shared store each minute for each replica of the Service. The label `repo` holds the repositories of `service.repos` and `other`. No setting and no dependency is new.

## Feasibility
Queries on the cluster on 2026-12-25:

- `max(max_over_time(timestamp(devops_cli_service_budget_spent_requests)[7d:30m]))` gives 2026-12-22 04:29 UTC.
- The expression of the alert gives 11 to 15 seconds in each of the 9 half hours with no fault from 18:08 UTC, and 770 to 17,597 seconds in the hours with the fault.
- The full window was `all/hour` in each log line of 01:00, 08:00 and 14:00 UTC.

## Existing Tool Considered
`limits` keeps the window and gives its count (`get_window_stats`), and `RequestWindows.spent` reads it already. The periodic step is one more entry in the list of `ServiceManager`, beside the probe of the Job creates.
