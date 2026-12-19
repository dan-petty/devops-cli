# Tasks

## 1. Writes threshold in the rule and its fixture (behavior)

- [ ] 1.1 In `tests/fixtures/prometheus_rules/roadmap_service_activity_tests.yaml`, raise each `RoadmapServiceGitHubWritesHigh` case above 600 writes and add the quiet cases: rename the first case `More than 600 REST writes in an hour fire; reads, GraphQL and a workstation's writes do not count`, with POST `'0+7x90'` and PATCH `'0+4x90'` (summary 660) and the GET, GraphQL and `devops-cli` series `'0+20x90'`; add after it `360 writes in an hour stay quiet` with interval 1m, POST `'0+4x90'`, PATCH `'0+2x90'` and the same GET, GraphQL and `devops-cli` series `'0+20x90'` at 90m, quiet; in the stage Jobs case use POST `'0+6x90'` of `job="roadmap-service"` and POST `'0+6x90'` of `job="roadmap-stage"` (summary 720); in the stream that starts in the hour case use `'_x12 550+10x11'` at 115m (summary 660); in the no-`method`-label case use `'0+11x90'` (quiet); and add `307 writes in an hour stay quiet` with interval 1m, POST `'0+5x90'` of `row="refine"`, POST `'_x60 0+7x1'` of `row="intake"` and the `kubernetes-pods` series `'0+20x90'` at 90m, quiet. Keep the 240-write quiet case. In each firing case set the expected description to `The roadmap Service sent more than 600 GitHub writes, such as comments, labels and issue edits, in one hour (docs/CLUSTER.md, Roadmap service).`. Watch the firing cases fail before the rule change.
  - Verification: `$ uv run pytest -n 0 tests/prometheus/test_k8s_monitoring_alerting.py -k "test_promtool_accepts_every_alert_rule"`
- [ ] 1.2 In `k8s/devops/monitoring/prometheus-rules-values.yaml`, change the threshold of `RoadmapServiceGitHubWritesHigh` from `) > 300` to `) > 600` at line 445 and its description from `more than 300` to `more than 600` at line 451; in the comment above `RoadmapServiceSelfDeliveriesHigh`, change `above 300 writes an hour` to `above 600 writes an hour` at line 458. Keep the expression, `for: 0m`, the labels, the group, the summary, the description tail `(docs/CLUSTER.md, Roadmap service)` and the rule `RoadmapServiceSelfDeliveriesHigh`.
  - Verification: `$ uv run pytest -n 0 tests/prometheus/test_k8s_monitoring_alerting.py -k "test_promtool_accepts_every_alert_rule"`
  - Verification: `$ uv run pre-commit run pint --hook-stage manual --all-files`

## 2. Documents (documents)

- [ ] 2.1 In `docs/CLUSTER.md`, update the `RoadmapServiceGitHubWritesHigh` row of the Alerting table from more than 300 to more than 600 GitHub writes in 1 hour, and add that the shared hourly request window of the installation (`service.github_requests_per_hour`, 500 by default) admits at most that many requests of the Service and the cluster Jobs in an hour, so the rule fires only when that budget is above 600. In `k8s/README.md`, update the matching row of the Alerting table to more than 600 REST GitHub writes in the last hour.
  - Verification: `$ uv run pre-commit run docs-check --hook-stage manual --all-files`
  - Verification: `$ uv run pytest -n 0 tests/prometheus/test_k8s_monitoring_alerting.py -k "test_every_active_product_alert_has_a_row_in_the_alerting_table or test_each_row_of_the_alerting_table_renders_every_cell"`
  - Verification: `$ ! git grep -n -E "more than 300 (GitHub|REST)" docs/CLUSTER.md k8s/README.md k8s/devops/monitoring/prometheus-rules-values.yaml tests/fixtures/prometheus_rules/roadmap_service_activity_tests.yaml`

## Workflow follow-up

- Archive the change as the last commit of the pull request, after every task is ticked: `uv run devops openspec archive 10776-warning-alert-roadmapservicegithubwriteshigh`.
- Pending an agent: after the release that carries this change is deployed to homelab, run `uv run devops prometheus query 'sum(increase(devops_cli_github_requests_total{job=~"roadmap-service|roadmap-stage", method=~"POST|PUT|PATCH|DELETE", resource!="graphql"}[1h]))' --format json`, `uv run devops prometheus query 'devops_cli_service_budget_limit_requests{job="roadmap-service"}' --format json` and `uv run devops prometheus alerts list --state all`, and post in one comment the live write count, the live hourly request budget and that `RoadmapServiceGitHubWritesHigh` is not active.
- Pending a person: mark the pull request ready and merge it, because a pull request outside homelab merges only by a person.
