# Spec Delta

## ADDED Requirements

### Requirement: The command takes the Loki address
`devops telemetry usage-errors` SHALL accept `--loki-url` and use it, in the report and in the dry-run plan, in place of the setting `loki.url`.

#### Scenario: Dry run uses `--loki-url` when `loki.url` is empty
- **WHEN** `devops telemetry usage-errors --source loki --loki-url http://192.0.2.10:3100 --dry-run` runs with `loki.url` empty
- **THEN** the command exits 0, prints a planned `GET http://192.0.2.10:3100/loki/api/v1/query_range` request, and sends zero HTTP requests

#### Scenario: Report query uses `--loki-url` in place of `loki.url`
- **WHEN** `devops telemetry usage-errors --source loki --loki-url http://192.0.2.10:3100 --format json` runs with `loki.url` empty or set to another address
- **THEN** the command exits 0 and queries `http://192.0.2.10:3100/loki/api/v1/query_range`
