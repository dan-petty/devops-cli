# Proposal: #8441

## Why
The `roadmap-service-webhooks` alert group monitors refused webhook deliveries (`RoadmapServiceWebhooksRejected`) and failed GitHub deliveries (`RoadmapServiceWebhookDeliveriesFailed`), but neither fires when GitHub stops sending subscribed events such as `issues` (#7944). Because `devops_cli_service_webhook_deliveries_total` initializes zeroed event/outcome series when routes start (#3495), a missing subscription leaves the `issues` series flat at zero (or absent if no series exists). Adding an absence alert catches silent webhook subscription or scrape stops within 6 hours.

## What Changes
- Add alert `RoadmapServiceWebhookEventMissing` (severity `warning`) to `roadmap-service-webhooks` in `k8s/devops/monitoring/prometheus-rules-values.yaml`, firing when `sum(increase(devops_cli_service_webhook_deliveries_total{job="roadmap-service", event="issues", outcome!="rejected"}[6h])) == 0` or `absent(devops_cli_service_webhook_deliveries_total{job="roadmap-service", event="issues", outcome!="rejected"})`.
- Add promtool rule unit test cases to `tests/fixtures/prometheus_rules/roadmap_service_webhooks_tests.yaml` covering: 6 hours of only `check_suite` deliveries with flat `issues` series, missing `issues` series (`absent`), hourly `issues` deliveries staying quiet, and a counter reset 1 hour before evaluation staying quiet.
- Document `RoadmapServiceWebhookEventMissing` in the alert table in `docs/CLUSTER.md` next to `RoadmapServiceWebhookDeliveriesFailed` with remediation steps for App event subscriptions (#7944) and the `/metrics` scrape.

## Capabilities
- `roadmap-service-webhooks`: Alert when no non-rejected `issues` webhook delivery is recorded in 6 hours or the series is absent.

## Impact
- `k8s/devops/monitoring/prometheus-rules-values.yaml`
- `tests/fixtures/prometheus_rules/roadmap_service_webhooks_tests.yaml`
- `docs/CLUSTER.md`

## Feasibility
Confirmed in `k8s/devops/monitoring/prometheus-rules-values.yaml` (`roadmap-service-webhooks` group lines 297-319), `tests/fixtures/prometheus_rules/roadmap_service_webhooks_tests.yaml`, `docs/CLUSTER.md` (line 163), and `tests/prometheus/test_k8s_monitoring_alerting.py` (which runs `promtool check rules` and `promtool test rules` against `PROMTOOL_UNIT_TESTS`).

## Existing Tool Considered
Alternatives check recorded verdict `covers` using Prometheus (`https://github.com/prometheus/prometheus`, Apache-2.0), whose `increase()` and `absent()` PromQL functions plus `promtool` unit tests cover the absence check. The remediation runbook (`docs/CLUSTER.md`) and alert annotations cover what Prometheus lacks (checking GitHub App subscriptions and `/metrics` scraping). No new code or tool is introduced.
