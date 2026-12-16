# Tasks

## 1. Ratio alert rule (behavior)

- [x] 1.1 In `tests/fixtures/prometheus_rules/roadmap_service_activity_tests.yaml`, replace the two `RoadmapServiceSelfDeliveriesHigh` cases with the ratio cases: interval 6m with self `'0+30x20'` (300 deliveries an hour) and writes `'0+25x20'` (250 writes an hour) at 90m stays quiet (ratio 1.2); interval 1m with self `'0+5x120'` and writes `'0+1x120'` stays quiet at 60m and fires at 90m with summary `5.0` and the new description; interval 2m with self `'0+10x60'` (300 deliveries an hour) and writes `'0+1x60'` (30 writes an hour) at 100m stays quiet (ratio 10, fewer than 50 writes). Watch the fire case fail before the rule change.
  - Verification: `$ uv run pytest -n 0 tests/prometheus/test_k8s_monitoring_alerting.py -k "test_promtool_accepts_every_alert_rule"`
- [x] 1.2 In `k8s/devops/monitoring/prometheus-rules-values.yaml`, replace the `RoadmapServiceSelfDeliveriesHigh` expression with the ratio expression of `design.md`: the numerator sums `increase(devops_cli_service_webhook_deliveries_total{job="roadmap-service", outcome="self"}[1h])`; the denominator and the `>= 50` guard both use the exact write-count expression of `RoadmapServiceGitHubWritesHigh` (`job=~"roadmap-service|roadmap-stage"`, `method=~"POST|PUT|PATCH|DELETE"`, `resource!="graphql"`, with the `last_over_time(...[1h]) unless last_over_time(...[1h] offset 1h) or increase(...[1h])` form). Set `for: 30m`, summary `The roadmap Service got {{ printf "%.1f" $value }} deliveries of its own writes for each GitHub write in the last hour`, description `The roadmap Service got more than 4 webhook deliveries of its own writes for each GitHub write in the last hour, while it made at least 50 GitHub writes in that hour, for 30 minutes (docs/CLUSTER.md, Roadmap service).`, and update the comment above the rule to describe the ratio and the 50-write floor.
  - Verification: `$ uv run pytest -n 0 tests/prometheus/test_k8s_monitoring_alerting.py -k "test_promtool_accepts_every_alert_rule"`
  - Verification: `$ uv run pre-commit run pint --hook-stage manual --all-files`

## 2. Documents (documents)

- [x] 2.1 In `docs/CLUSTER.md`, update the `RoadmapServiceSelfDeliveriesHigh` row of the Alerting table: it fires when the Service got more than 4 webhook deliveries of its own writes for each GitHub write in 1 hour, with at least 50 GitHub writes in that hour, for 30 minutes; set the `For` cell to `30m`; keep the action that finds the repository in the `outcome` `self` lines and removes it from the App installation while the loop runs (#7038). In `k8s/README.md`, update the matching Alerting table row to the same ratio, floor and `For` cell `30m`.
  - Verification: `$ uv run pre-commit run docs-check --hook-stage manual --all-files`
  - Verification: `$ uv run pytest -n 0 tests/prometheus/test_k8s_monitoring_alerting.py -k "test_every_active_product_alert_has_a_row_in_the_alerting_table or test_each_row_of_the_alerting_table_renders_every_cell"`
  - Verification: `$ git grep -n -F RoadmapServiceSelfDeliveriesHigh k8s/devops/monitoring/prometheus-rules-values.yaml tests/fixtures/prometheus_rules/roadmap_service_activity_tests.yaml docs/CLUSTER.md k8s/README.md`

## Workflow follow-up

- Archive the change as the last commit of the pull request, after every task is ticked: `uv run devops openspec archive 10065-warning-alert-roadmapserviceselfdeliverieshigh`.
- Pending an agent: after the release that carries this change is deployed to homelab, run `uv run devops prometheus alerts list --state all` and `uv run devops prometheus query 'sum(increase(devops_cli_service_webhook_deliveries_total{job="roadmap-service", outcome="self"}[1h])) / sum(increase(devops_cli_github_requests_total{job=~"roadmap-service|roadmap-stage", method=~"POST|PUT|PATCH|DELETE", resource!="graphql"}[1h]))' --format json`, and post in one comment that `RoadmapServiceSelfDeliveriesHigh` is not active and the ratio is below 4.
- Pending a person: mark the pull request ready and merge it, because a pull request outside homelab merges only by a person.
