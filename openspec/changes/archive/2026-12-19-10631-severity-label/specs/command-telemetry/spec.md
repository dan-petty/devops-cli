## ADDED Requirements

### Requirement: A counted run carries its severity
The three counters `devops_cli_command_total`, `devops_cli_roadmap_tool_calls_total` and `devops_cli_service_jobs_total` SHALL carry the label `severity`: `ok`, `warning`, `handled_error` or `unhandled_error`. The labels `status`, `outcome` and `result` SHALL NOT change. A run that logs a WARNING and does not fail SHALL be `warning`; a `DevOpsCLIError` or usage error `handled_error`; any other uncaught exception `unhandled_error`. A tool call has no `warning`.

#### Scenario: Command that logs a warning
- **WHEN** The test `test_each_command_path_records_its_severity` in `tests/telemetry/test_run_severity.py` runs a command that logs a record at WARNING and exits 0
- **THEN** the status is `ok` and the severity is `warning`

#### Scenario: Command that raises an uncaught exception
- **WHEN** The same test runs a command that raises a `RuntimeError`
- **THEN** the status is `error` and the severity is `unhandled_error`

#### Scenario: Service job that fails
- **WHEN** The test `test_a_row_counts_its_severity_beside_its_result` in `tests/roadmap/test_roadmap_run_job_counts.py` runs a row that raises `SharedStateUnavailableError`, and a row that raises a `RuntimeError`
- **THEN** the first job counts `handled_error` and the second counts `unhandled_error`, both under the result `error`
