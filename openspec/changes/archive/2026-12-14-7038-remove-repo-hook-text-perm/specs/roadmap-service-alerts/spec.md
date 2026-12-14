## REMOVED Requirements

### Requirement: The installation token reads the hooks
**Reason**: The Service reads App webhook deliveries with an App JWT (`GET /app/hook/deliveries`) and no code reads repository hooks, so no installation token requests `repository_hooks: read` (#7038).
**Migration**: Remove `repository_hooks: read` from `CONST_GITHUB_APP_METRICS_TOKEN_PERMISSIONS` and `ROW_TOKEN_PERMISSIONS[ServiceRow.METRICS]`.

## RENAMED Requirements

- FROM: `### Requirement: Failed deliveries of the hooks warn`
- TO: `### Requirement: Failed App deliveries warn`

## MODIFIED Requirements

### Requirement: The metrics row counts the failed deliveries of the hooks
Each time the metrics row runs, it SHALL read the App-wide delivery list `GET /app/hook/deliveries` with the App JWT, match failed deliveries to repositories by `repository_id` without detail reads, follow `Link` up to 10 pages until a delivery is older than the window start (last good read or 15 minutes), and set `devops_cli_service_webhook_delivery_failures` by `repo` and `code`.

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
The rule group `roadmap-service-webhooks` SHALL hold the warning alert `RoadmapServiceWebhookDeliveriesFailed`. It SHALL fire when `devops_cli_service_webhook_delivery_failures` of the job `roadmap-service`, added by `repo`, is more than 5. Its summary and its description SHALL name the repository, and its description SHALL end with `(docs/CLUSTER.md, Roadmap service)`. It SHALL NOT count the series of another job.

#### Scenario: More than 5 failed deliveries of one repository
- **WHEN** `promtool test rules` evaluates 5 failed App deliveries of one repository, then 6
- **THEN** `RoadmapServiceWebhookDeliveriesFailed` stays quiet at 5, and fires at 6 with the label `repo` of that repository

#### Scenario: Another repository and another job
- **WHEN** `promtool test rules` evaluates 3 failed App deliveries of another repository, and 20 of the job `devops-cli`
- **THEN** `RoadmapServiceWebhookDeliveriesFailed` does not fire for them

#### Scenario: The refusals end
- **WHEN** the gauge goes from 8 to 0
- **THEN** `RoadmapServiceWebhookDeliveriesFailed` stops
