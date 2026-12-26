## MODIFIED Requirements

### Requirement: An error record keeps its traceback
A `logger.error` call in an `except` block SHALL pass `exc_info=True`, or SHALL be a `logger.exception` call. Ruff SHALL select `TRY400`, and a record of a configuration fault that drops the traceback SHALL carry `# noqa: TRY400` with its reason.

#### Scenario: A state file cannot be written
- **WHEN** a process with no `valkey-roadmap` cannot write its file of consecutive failures
- **THEN** the log holds one ERROR record whose `exc_info` is the `OSError` of the write

#### Scenario: The Ruff rule holds
- **WHEN** `uv run ruff check --select TRY400 src tests` runs
- **THEN** it reports no hit
