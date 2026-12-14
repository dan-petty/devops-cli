# Spec Delta

## ADDED Requirements

### Requirement: The metrics row counts the failed App deliveries
Each time the metrics row runs, it SHALL read the App-wide delivery list `GET /app/hook/deliveries` with the App JWT and SHALL take the repository of a delivery from its `repository_id`. It SHALL count from its last good read of the repository, or 15 minutes before the read when that is earlier, and SHALL set `devops_cli_service_webhook_delivery_failures` by `repo` and `code` to the deliveries that are not 2xx.

#### Scenario: Two refusals in the window
- **WHEN** the first read of a process finds, for the `repository_id` of the repository, two 403 answers of the last 15 minutes, one 202 answer and one 403 answer from before the 15 minutes
- **THEN** the gauge of code `403` is 2, and the read sets no gauge for code `202`

#### Scenario: A delivery of another repository
- **WHEN** the list holds a failed delivery of another `repository_id`
- **THEN** the gauge of the repository counts none of it

#### Scenario: A gap longer than the window over two pages
- **WHEN** a read comes 30 minutes after the last good read, and the failed deliveries since then fill one page and go on in the next
- **THEN** the read follows the link to the second page, counts each failed delivery since the last read, counts none from before it, and stops at the second page

#### Scenario: A read that fails
- **WHEN** a read fails between two good reads
- **THEN** the next read counts from the last good read

#### Scenario: A gap of hours
- **WHEN** the failed deliveries since the last good read fill more than 10 pages
- **THEN** the read reads 10 pages and logs a warning that names the page cap

## MODIFIED Requirements

### Requirement: The gauge of failed deliveries follows the last read
A code that the last read of the repository set and this read does not find SHALL go to 0. A read that fails SHALL fail the row and SHALL leave the gauge at the value of the last read.

#### Scenario: The refusals end
- **WHEN** a read sets the code `403` to 2, and the next read finds no failed delivery
- **THEN** the gauge of code `403` is 0

#### Scenario: A refused read
- **WHEN** GitHub refuses the read of the App deliveries
- **THEN** the read raises `GitHubOperationError`, and the gauge keeps the value of the last read

### Requirement: Failed App deliveries warn
The rule group `roadmap-service-webhooks` SHALL hold the warning alert `RoadmapServiceWebhookDeliveriesFailed`. It SHALL fire when `devops_cli_service_webhook_delivery_failures` of the job `roadmap-service`, added by `repo`, is more than 5. Its summary and its description SHALL name the repository, and its description SHALL end with `(docs/CLUSTER.md, Roadmap service)`. It SHALL NOT count the series of another job.

#### Scenario: More than 5 failed deliveries of one repository
- **WHEN** `promtool test rules` evaluates 5 failed deliveries of one repository, then 6
- **THEN** `RoadmapServiceWebhookDeliveriesFailed` stays quiet at 5, and fires at 6 with the label `repo` of that repository

#### Scenario: Another repository and another job
- **WHEN** `promtool test rules` evaluates 3 failed deliveries of another repository, and 20 of the job `devops-cli`
- **THEN** `RoadmapServiceWebhookDeliveriesFailed` does not fire for them

#### Scenario: The refusals end
- **WHEN** the gauge goes from 8 to 0
- **THEN** `RoadmapServiceWebhookDeliveriesFailed` stops

## REMOVED Requirements

### Requirement: The metrics row counts the failed deliveries of the hooks
**Reason**: The read that this requirement describes is gone: the metrics row reads the App-wide delivery list with the App JWT, not the active hooks of its repository (`src/devops_cli/github/hook_deliveries.py:112-137`). Its scenario names also count one hook and one inactive hook, which the App list has no room for.
**Migration**: The requirement "The metrics row counts the failed App deliveries" states the read, the window and the gauge.

### Requirement: The installation token reads the hooks
**Reason**: No code reads a repository hook (`git grep -n '/hooks' -- src` finds no read of `repos/<owner>/<repo>/hooks`), so the metrics token no longer asks for `repository_hooks: read`. The requirement named a permission that the Service does not use, which breaks least privilege.
**Migration**: The scenarios of "Each installation token asks only for the roadmap jobs' permissions" in `github-app-identity` state the request, which asks for `administration: read` and for no repository hook permission.

## RENAMED Requirements

- FROM: `### Requirement: Failed deliveries of the hooks warn`
- TO: `### Requirement: Failed App deliveries warn`
