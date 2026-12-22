# Tasks

## 1. Remove the alert and update its rule tests

Kind: manifests. Reads: `k8s/devops/monitoring/prometheus-rules-values.yaml`, `tests/fixtures/prometheus_rules/roadmap_service_webhooks_tests.yaml`. Changes: `k8s/devops/monitoring/prometheus-rules-values.yaml`, `tests/fixtures/prometheus_rules/roadmap_service_webhooks_tests.yaml`.

- [x] 1.1 In `k8s/devops/monitoring/prometheus-rules-values.yaml`, delete the alert rule `RoadmapServiceWebhooksRejected` (lines 391-398) from the group `roadmap-service-webhooks`. Rewrite the group comment (lines 382-388) to state that the group holds alerts on GitHub's record of failed App deliveries and on missing subscribed events, and that the local counter `devops_cli_service_webhook_deliveries_total` with outcome `rejected` has no alert because forged deliveries increment it and GitHub does not record them. In the description of `RoadmapServiceWebhookDeliveriesFailed` (line 411), replace `A 403 with the header Server: cloudflare comes from the Cloudflare edge, which RoadmapServiceWebhooksRejected cannot see.` with `A 403 with the header Server: cloudflare comes from the Cloudflare edge, so the route does not see the delivery.` Keep the rest of the description, the expression `sum by (repo) (devops_cli_service_webhook_delivery_failures{job="roadmap-service"}) > 5`, `for: 0m`, severity `warning`, and the rule and comment of `RoadmapServiceWebhookEventMissing`.
  - Verification: `$ uv run pre-commit run pint --all-files --hook-stage manual`
  - Verification: `$ ! git grep -n "RoadmapServiceWebhooksRejected" k8s/devops/monitoring/prometheus-rules-values.yaml`
- [x] 1.2 In `tests/fixtures/prometheus_rules/roadmap_service_webhooks_tests.yaml`, update the header comment (lines 1-12) to describe the group without a rejected-delivery alert. Replace the three `RoadmapServiceWebhooksRejected` cases (lines 17-82) with one case named `A burst of rejected deliveries with no failed App delivery stays quiet`: keep a rejected series that rises above 20 in 15 minutes (the `0x29 5+5x10` series from minute 30), an accepted series, a rejected series of job `devops-cli`, and a `devops_cli_service_webhook_delivery_failures` series of `example/app` with code `401` at `0`; add `alert_rule_test` entries at `eval_time: 34m` for `RoadmapServiceWebhooksRejected` with `exp_alerts: []` and for `RoadmapServiceWebhookDeliveriesFailed` with `exp_alerts: []`. Add a case named `A secret mismatch with code 401 fires RoadmapServiceWebhookDeliveriesFailed`: the series `devops_cli_service_webhook_delivery_failures{job="roadmap-service", repo="example/app", code="401"}` with `0x9 6x10`, evaluated at `15m`, with `exp_labels` `severity: warning` and `repo: example/app`, summary `GitHub could not deliver 6 webhook deliveries of example/app since the last read`, and the description from task 1.1. In the two existing `RoadmapServiceWebhookDeliveriesFailed` firing cases (lines 115 and 132), replace the expected description with the description from task 1.1, which holds `the route` and does not hold `RoadmapServiceWebhooksRejected`.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py`
  - Verification: `$ ! git grep -n "RoadmapServiceWebhooksRejected cannot see" tests/fixtures/prometheus_rules/roadmap_service_webhooks_tests.yaml`

## 2. Update the Alerting documents

Kind: documents. Reads: `docs/CLUSTER.md`, `k8s/README.md`, `k8s/devops/monitoring/prometheus-rules-values.yaml`, `openspec/specs/roadmap-service-alerts/spec.md`. Changes: `docs/CLUSTER.md`, `k8s/README.md`.

- [x] 2.1 In `docs/CLUSTER.md`, replace the sentence `RoadmapServiceWebhooksRejected fires when the route rejects more than 20 deliveries in 15 minutes (Alerts).` in the Webhook route section (line 142) with a statement that the local rejection counter has no alert because a forged delivery counts as rejected and GitHub does not record it, and that `RoadmapServiceWebhookDeliveriesFailed` watches the failed App deliveries that GitHub records (Alerts). Delete the `RoadmapServiceWebhooksRejected` row of the Alerting table (line 171). In the `RoadmapServiceWebhookDeliveriesFailed` row (line 172), replace `A 401 or a 429 is a refusal of the route (`RoadmapServiceWebhooksRejected`).` with `A 401 is a refusal of the route: check that the App webhook secret matches service.github_app.webhook_secret (step 8, step 9). A 429 is the rate limit of the Gateway (Webhook route).` Keep the rest of the row and both sections in ASD-STE100.
  - Verification: `$ uv run pre-commit run docs-check --all-files --hook-stage manual`
  - Verification: `$ ! git grep -n "RoadmapServiceWebhooksRejected" docs/CLUSTER.md`
- [x] 2.2 In `k8s/README.md`, delete the `RoadmapServiceWebhooksRejected` row of the Alerting table (line 364). Keep the rows for `RoadmapServiceWebhookDeliveriesFailed` and `RoadmapServiceWebhookEventMissing` and the other alerts of the group.
  - Verification: `$ ! git grep -n "RoadmapServiceWebhooksRejected" k8s/README.md`
  - Verification: `$ uv run pre-commit run docs-check --all-files --hook-stage manual`

## 3. Integration checks

Kind: other. Reads: `k8s/devops/monitoring/prometheus-rules-values.yaml`, `tests/fixtures/prometheus_rules/roadmap_service_webhooks_tests.yaml`, `docs/CLUSTER.md`, `k8s/README.md`, `openspec/changes/10923-warning-alert-roadmapservicewebhooksrejected/specs/roadmap-service-alerts/spec.md`, `openspec/changes/10923-warning-alert-roadmapservicewebhooksrejected/specs/roadmap-service-counters/spec.md`. Changes: none.

- [x] 3.1 Run the rule tests, the Alerting table check, the manifest and document checks, and the change validation after the work of groups 1 and 2.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py`
  - Verification: `$ uv run pre-commit run pint --all-files --hook-stage manual`
  - Verification: `$ uv run pre-commit run docs-check --all-files --hook-stage manual`
  - Verification: `$ uv run devops openspec validate 10923-warning-alert-roadmapservicewebhooksrejected --strict`
  - Verification: `$ make lint`

## Workflow follow-up

- Archive the change as the last commit of the pull request, after every task is ticked and the checks pass: `uv run devops openspec archive 10923-warning-alert-roadmapservicewebhooksrejected`.
- Pending an agent: after the release that carries this change is deployed to homelab, run `uv run devops prometheus query 'ALERTS{alertname="RoadmapServiceWebhooksRejected"}' --format json` and `uv run devops prometheus query 'sum(increase(devops_cli_service_webhook_deliveries_total{job="roadmap-service", outcome="rejected"}[15m]))' --format json`, and post in one comment on #10923 that no `RoadmapServiceWebhooksRejected` alert series exists and the local rejection counter still reports the rejected deliveries.
