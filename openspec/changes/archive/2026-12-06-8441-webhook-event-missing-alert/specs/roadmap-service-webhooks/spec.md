## ADDED Requirements

### Requirement: Absence alert for missing issues webhook deliveries
The alert group `roadmap-service-webhooks` in `k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL define `RoadmapServiceWebhookEventMissing` with severity `warning`, firing when `sum(increase(devops_cli_service_webhook_deliveries_total{job="roadmap-service", event="issues", outcome!="rejected"}[6h])) == 0` or `absent(devops_cli_service_webhook_deliveries_total{job="roadmap-service", event="issues", outcome!="rejected"})`.

#### Scenario: Six hours of only check_suite deliveries fire
- **WHEN** promtool evaluates `tests/fixtures/prometheus_rules/roadmap_service_webhooks_tests.yaml` where 6 hours hold `check_suite` deliveries and zero non-rejected `issues` deliveries
- **THEN** `RoadmapServiceWebhookEventMissing` fires with severity `warning`

#### Scenario: Missing issues series fires
- **WHEN** promtool evaluates `tests/fixtures/prometheus_rules/roadmap_service_webhooks_tests.yaml` with `check_suite` series and no non-rejected `issues` series
- **THEN** `RoadmapServiceWebhookEventMissing` fires with severity `warning`

#### Scenario: Hourly issues deliveries and counter resets stay quiet
- **WHEN** promtool evaluates `tests/fixtures/prometheus_rules/roadmap_service_webhooks_tests.yaml` with one hourly non-rejected `issues` delivery or a counter reset 1 hour before evaluation after prior `issues` deliveries
- **THEN** `RoadmapServiceWebhookEventMissing` does not fire

### Requirement: Runbook row documents RoadmapServiceWebhookEventMissing
`docs/CLUSTER.md` SHALL include a row for `RoadmapServiceWebhookEventMissing` next to `RoadmapServiceWebhookDeliveriesFailed` directing the reader to inspect GitHub App event subscriptions (#7944) and the `/metrics` scrape of the Service.

#### Scenario: Alert table contains the row
- **WHEN** searching `docs/CLUSTER.md` for `RoadmapServiceWebhookEventMissing`
- **THEN** one row in the alert table names App event subscriptions (#7944) and the `/metrics` scrape
