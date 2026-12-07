# Alert on three consecutive implement failures of one class

## Why

Closes #6039. The roadmap Service counts the consecutive failures of the implement job for each repository and failure class in the gauge `devops_cli_service_implement_consecutive_failures` (#3069). No alert rule reads it, so when one failure class stops the implement job of one repository 3 times or more, only a dashboard panel shows it and no person gets a signal.

## What Changes

- The group `roadmap-service` of `k8s/devops/monitoring/prometheus-rules-values.yaml` adds the alert `RoadmapServiceImplementConsecutiveFailures`: `max by (repo, class) (devops_cli_service_implement_consecutive_failures{job="roadmap-service"}) >= 3`, `for: 0m`, severity `warning`.
- Cases in `tests/fixtures/prometheus_rules/roadmap_service_tests.yaml` show that the alert fires at 3, stays quiet at 2, at 0 and for a workstation, and keeps firing when the series moves to a new pod.
- The gauge joins `SERVED_SERIES`. The Alerting table of `k8s/README.md` and the Alerts table of `docs/CLUSTER.md` get a row.
- The capability `roadmap-service-alerts` gains the requirement.

## Capabilities

- `roadmap-service-alerts`: an alert for three consecutive implement failures of one class.

## Impact

A person gets a warning when one class stops the implement job of a repository 3 times in a row. `RoadmapServiceItemStuck` (#5495) still covers an item that stays in one phase, and no rule reads `devops_cli_roadmap_item_age_seconds` or `devops_cli_roadmap_stalled_items` for this alert.

## Feasibility

- The gauge exists with the labels `repo` and `class` (`src/devops_cli/roadmap/implement/consecutive_failures.py`, `CONST_SERVICE_METRIC_IMPLEMENT_CONSECUTIVE_FAILURES`), and the issue records a live series with `job="roadmap-service"`.
- `promtool` is installed, so the unit test runs.

## Existing Tool Considered

Prometheus alerting rules and `promtool test rules`, which the repository already deploys and runs. The change adds one rule and its cases, and no code: about 10k tokens and 1 hour.
