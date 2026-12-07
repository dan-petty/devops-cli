# Spec Delta

## MODIFIED Requirements

### Requirement: App hook deliveries reader
The hook delivery reader SHALL read App webhook deliveries via `GET /app/hook/deliveries` using the Service App JWT, MUST find the repository of a delivery from the `repository_id` of the list item, MUST NOT send `GET /app/hook/deliveries/{delivery_id}`, and MUST NOT read per-repository `/repos/<owner>/<name>/hooks` routes. It SHALL refuse a repository whose id is 0.

#### Scenario: Failed App delivery for repository
- **WHEN** `report_delivery_failures` reads a failed App delivery within the active window whose `repository_id` is the id of the target repository
- **THEN** it requests `/app/hook/deliveries` list routes only, sends no detail request and updates `devops_cli_service_webhook_delivery_failures`

#### Scenario: A repository with no id
- **WHEN** `report_delivery_failures` runs with the id 0
- **THEN** it raises `GitHubOperationError` and sends no request

## ADDED Requirements

### Requirement: One delivery list read for each interval
The hook delivery reader SHALL hold the delivery list for 13 minutes, the interval of the metrics row, so the repositories of the Service share one read. A repository that counts from a time earlier than the held list reaches SHALL get a new read. A repository SHALL count from the time of the read that served it.

#### Scenario: Two repositories in one interval
- **WHEN** `uv run pytest tests/github/test_hook_deliveries.py` runs the rounds of 2 repositories in the same interval
- **THEN** the test counts 1 `GET /app/hook/deliveries` request, and the gauge of each repository and each status code holds the failures with its id

#### Scenario: The hold ends
- **WHEN** a round runs after the 13 minutes
- **THEN** the list is read again and a new failure is counted
