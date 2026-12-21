## ADDED Requirements

### Requirement: The failed delivery alert description names the route
The description of `RoadmapServiceWebhookDeliveriesFailed` in `k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL say that the Cloudflare edge refuses before the route. It SHALL NOT name `RoadmapServiceWebhooksRejected`.

#### Scenario: The firing case asserts the description
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool firing case of `RoadmapServiceWebhookDeliveriesFailed`
- **THEN** the command exits 0 and the `description` annotation of the firing series holds `the route` and does not hold `RoadmapServiceWebhooksRejected`

## MODIFIED Requirements

### Requirement: The webhook route has its own alert group
The rule group `roadmap-service-webhooks` in `k8s/devops/monitoring/prometheus-rules-values.yaml`, separate from the group `roadmap-service`, SHALL hold the warning alerts `RoadmapServiceWebhookDeliveriesFailed` and `RoadmapServiceWebhookEventMissing`, and SHALL NOT hold an alert on `devops_cli_service_webhook_deliveries_total` with the outcome `rejected`. Each description SHALL end with `(docs/CLUSTER.md, Roadmap service)`, and that section SHALL name each alert.

#### Scenario: The rule names the Service
- **WHEN** `promtool check rules` validates `k8s/devops/monitoring/prometheus-rules-values.yaml`
- **THEN** each selector of `devops_cli_service_webhook_deliveries_total` has `job="roadmap-service"`, and no alert rule selects `outcome="rejected"`

#### Scenario: The README section
- **WHEN** `uv run pre-commit run docs-check --all-files --hook-stage manual` runs
- **THEN** each description points to the section, and the section names each alert

#### Scenario: A burst of rejected deliveries stays quiet
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case of `tests/fixtures/prometheus_rules/roadmap_service_webhooks_tests.yaml` with the local rejection counter above 20 in 15 minutes and `devops_cli_service_webhook_delivery_failures` at zero
- **THEN** the command exits 0 and the case shows no firing series for `RoadmapServiceWebhooksRejected`

### Requirement: Failed App deliveries warn
The rule group `roadmap-service-webhooks` SHALL hold the warning alert `RoadmapServiceWebhookDeliveriesFailed`. It SHALL fire when `devops_cli_service_webhook_delivery_failures` of the job `roadmap-service`, added by `repo`, is more than 5. Its summary and its description SHALL name the repository. Its description SHALL name the unresolved deliveries and the redeliver row, and SHALL end with `(docs/CLUSTER.md, Roadmap service)`. It SHALL NOT count the series of another job.

#### Scenario: More than 5 failed deliveries of one repository
- **WHEN** `promtool test rules` evaluates 5 unresolved failed App deliveries of one repository, then 6
- **THEN** `RoadmapServiceWebhookDeliveriesFailed` stays quiet at 5, and fires at 6 with the label `repo` of that repository

#### Scenario: A secret mismatch fires the existing alert
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case with `devops_cli_service_webhook_delivery_failures` above 5 and code `401` for one repository
- **THEN** the command exits 0 and the case shows a firing series for `RoadmapServiceWebhookDeliveriesFailed` with the label `repo` of that repository

#### Scenario: Another repository and another job
- **WHEN** `promtool test rules` evaluates 3 failed App deliveries of another repository, and 20 of the job `devops-cli`
- **THEN** `RoadmapServiceWebhookDeliveriesFailed` does not fire for them

#### Scenario: The refusals end
- **WHEN** the gauge goes from 8 to 0
- **THEN** `RoadmapServiceWebhookDeliveriesFailed` stops

#### Scenario: The description names the unresolved deliveries and the redeliver row
- **WHEN** `promtool test rules` evaluates 6 unresolved failed App deliveries of one repository
- **THEN** `RoadmapServiceWebhookDeliveriesFailed` fires, and its annotation `description` holds `unresolved` and `redeliver`, and ends with `(docs/CLUSTER.md, Roadmap service)`

## REMOVED Requirements

### Requirement: A burst of rejected webhook deliveries warns
**Reason**: `RoadmapServiceWebhooksRejected` fires on `devops_cli_service_webhook_deliveries_total` with the outcome `rejected`, which also counts forged and unsigned deliveries that GitHub does not record. `RoadmapServiceWebhookDeliveriesFailed` already watches the unresolved failed App deliveries that GitHub records.
**Migration**: Remove the alert rule from the group `roadmap-service-webhooks`, its rows from `docs/CLUSTER.md` and `k8s/README.md`, and its firing cases from `tests/fixtures/prometheus_rules/roadmap_service_webhooks_tests.yaml`. The Service keeps the counter `devops_cli_service_webhook_deliveries_total`; use `RoadmapServiceWebhookDeliveriesFailed` to alert on failed App deliveries.
