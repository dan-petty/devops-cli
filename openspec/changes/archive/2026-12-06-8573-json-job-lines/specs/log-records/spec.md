## ADDED Requirements

### Requirement: Job status, error, and fallback lines in job pods use JSON
`log_job_line` and `job_lines_to_stderr` SHALL write Job status lines, unhandled `fix-checks` and `fix-conflict` command errors, and `logging.lastResort` warnings to stderr as JSON lines with `time`, `level`, `logger`, and `message`.

#### Scenario: Telemetry fallback warning inside job_lines_to_stderr
- **WHEN** `devops_cli.telemetry` logs a warning via `logging.lastResort` inside `job_lines_to_stderr`
- **THEN** stderr receives one JSON object containing `time`, `level` equal to `WARNING`, `logger`, and the message

#### Scenario: Command error lines in fix-checks and fix-conflict
- **WHEN** `devops roadmap step fix-checks` or `fix-conflict` exits on an unhandled error
- **THEN** stderr receives one JSON object containing `time`, `level` equal to `ERROR`, and the error message
