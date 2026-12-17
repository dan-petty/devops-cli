# Spec Delta

## MODIFIED Requirements

### Requirement: The metrics row counts the failed deliveries of the hooks
Each time the metrics row runs, it SHALL read the App-wide delivery list `GET /app/hook/deliveries` with the App JWT, match failed deliveries to repositories by `repository_id` without detail reads, follow `Link` up to 10 pages until a delivery is older than the window start (last good read or 15 minutes), and set `devops_cli_service_webhook_delivery_failures` by `repo` and `code` to the unresolved failed deliveries.

#### Scenario: Two refusals in the window
- **WHEN** the first read of a process finds two 403 App deliveries of the last 15 minutes, one 202 answer and one 403 answer from before the 15 minutes
- **THEN** the gauge of code `403` is 2 from the App-wide delivery list read

#### Scenario: Two hooks and an inactive hook
- **WHEN** failed App deliveries for two watched repositories carry codes 403, 502 and 504
- **THEN** the gauge counts each repository's failed App deliveries by code without reading per-repository hooks

#### Scenario: A gap longer than the window over two pages
- **WHEN** a read comes 30 minutes after the last good read, and the failed App deliveries since then fill one page and go on in the next
- **THEN** the read follows the link to the second page, counts each failed delivery since the last read, counts none from before it, and asks for no third page

#### Scenario: A read that fails
- **WHEN** a read fails between two good reads
- **THEN** the next read counts from the last good read

#### Scenario: A gap of hours
- **WHEN** the failed App deliveries since the last good read fill more than 10 pages
- **THEN** the read reads 10 pages and logs a warning

### Requirement: Failed App deliveries warn
The rule group `roadmap-service-webhooks` SHALL hold the warning alert `RoadmapServiceWebhookDeliveriesFailed`. It SHALL fire when `devops_cli_service_webhook_delivery_failures` of the job `roadmap-service`, added by `repo`, is more than 5. Its summary and its description SHALL name the repository. Its description SHALL name the unresolved deliveries and the redeliver row, and SHALL end with `(docs/CLUSTER.md, Roadmap service)`. It SHALL NOT count the series of another job.

#### Scenario: More than 5 failed deliveries of one repository
- **WHEN** `promtool test rules` evaluates 5 unresolved failed App deliveries of one repository, then 6
- **THEN** `RoadmapServiceWebhookDeliveriesFailed` stays quiet at 5, and fires at 6 with the label `repo` of that repository

#### Scenario: Another repository and another job
- **WHEN** `promtool test rules` evaluates 3 failed App deliveries of another repository, and 20 of the job `devops-cli`
- **THEN** `RoadmapServiceWebhookDeliveriesFailed` does not fire for them

#### Scenario: The refusals end
- **WHEN** the gauge goes from 8 to 0
- **THEN** `RoadmapServiceWebhookDeliveriesFailed` stops

#### Scenario: The description names the unresolved deliveries and the redeliver row
- **WHEN** `promtool test rules` evaluates 6 unresolved failed App deliveries of one repository
- **THEN** `RoadmapServiceWebhookDeliveriesFailed` fires, and its annotation `description` holds `unresolved` and `redeliver`, and ends with `(docs/CLUSTER.md, Roadmap service)`

## ADDED Requirements

### Requirement: The metrics row counts only unresolved failed deliveries
The metrics row SHALL count a failed App webhook delivery in `devops_cli_service_webhook_delivery_failures` only when the App-wide list holds no delivery of the same `guid` at a newer position with a 2xx status code. A failed delivery whose `guid` has a 2xx answer at an older position only SHALL count.

#### Scenario: A later 2xx answer resolves a failed delivery
- **WHEN** the App-wide list of the window holds a failed 403 delivery of `example/app` with the `guid` `g1`, a failed 403 delivery of `example/app` with the `guid` `g2`, and a later 202 delivery with the `guid` `g2`
- **THEN** `report_delivery_failures` sets the gauge `devops_cli_service_webhook_delivery_failures` of `example/app` and code `403` to 1, and returns `{"403": 1}`

#### Scenario: A newer failure follows an earlier 2xx answer
- **WHEN** the App-wide list of the window holds a 202 delivery of `example/app` with the `guid` `g1` and a later failed 502 delivery of `example/app` with the `guid` `g1`
- **THEN** `report_delivery_failures` sets the gauge of `example/app` and code `502` to 1
