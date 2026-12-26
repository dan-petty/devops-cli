## MODIFIED Requirements

### Requirement: A row pod module writes only a declared series

A test SHALL fail when a module below `src/devops_cli/roadmap/` or `src/devops_cli/github/` writes a series to `GLOBAL_METRICS` that `SERVICE_SERIES_NAMES` does not hold. `SERVICE_SERIES_NAMES` SHALL hold 6 names, and the code of the Service process SHALL have a write of each one.

#### Scenario: A row pod module writes an undeclared series

- **WHEN** the guard of `tests/telemetry/test_row_pod_series.py` reads a sample module that writes a gauge which `SERVICE_SERIES_NAMES` does not hold
- **THEN** the guard gives a message with the file, the line and the name of the series

#### Scenario: The series that a row pod and the Service write

- **WHEN** the guard reads the writes of `shared_state.py` and `job_launcher.py`
- **THEN** it finds `devops_cli_service_budget_holds_total`, `devops_cli_service_budget_limit_requests`, `devops_cli_service_budget_spent_requests` and `devops_cli_service_job_create_refused`, and it gives no message for them

#### Scenario: The names of the Service

- **WHEN** a test reads `SERVICE_SERIES_NAMES`
- **THEN** it holds none of the 11 row pod series, and the guard finds a write of each of its 6 names in the code of the Service process
