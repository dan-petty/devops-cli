## ADDED Requirements

### Requirement: Loki reader accepts OTLP underscore-normalized usage labels
`_field` in `src/devops_cli/telemetry/usage_error_report.py` SHALL read `usage_<name>` stream labels in addition to `usage.<name>` and bare `<name>` fields so OTLP-ingested `cli_usage_error` records in Loki are aggregated and ranked.

#### Scenario: OTLP underscore stream labels in Loki response
- **WHEN** `devops telemetry usage-errors --source loki --format json` reads a Loki stream carrying `usage_kind`, `usage_caller`, `usage_command_path`, `usage_name`, `usage_suggestion`, and `usage_hinted` labels with line `cli_usage_error`
- **THEN** the command ranks the record and outputs the matching group row
