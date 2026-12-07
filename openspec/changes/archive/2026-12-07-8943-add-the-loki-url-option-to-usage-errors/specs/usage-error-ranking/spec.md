# Spec Delta

## ADDED Requirements

### Requirement: The command takes the Loki address
`devops telemetry usage-errors` SHALL accept `--loki-url` and use it, in the report and in the dry-run plan, in place of the setting `loki.url`.

#### Scenario: A Loki source with no setting
- **WHEN** `uv run pytest tests/telemetry/test_usage_error_report.py` runs `devops telemetry usage-errors --source loki --loki-url http://192.0.2.10:3100 --dry-run` with `loki.url` empty
- **THEN** the command exits 0 and the planned request names `http://192.0.2.10:3100/loki/api/v1/query_range`
