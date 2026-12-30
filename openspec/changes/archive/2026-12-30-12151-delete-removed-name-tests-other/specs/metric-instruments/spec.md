# Spec Delta

## ADDED Requirements

### Requirement: The alternatives coverage instruments are declared and documented
`INSTRUMENTS` SHALL hold the gauge `devops_cli_roadmap_alternatives_unchecked_items` (unit `1`), the gauge `devops_cli_roadmap_alternatives_oldest_check_age_seconds` (unit `s`) and the histogram `devops_cli_roadmap_alternatives_searches` (unit `1`). The alternatives job SHALL send them through `emit()`. `docs/TELEMETRY.md` SHALL list each one with its kind and its unit.

#### Scenario: The registry and the document list the three instruments
- **WHEN** `uv run pre-commit run docs-check --all-files --hook-stage manual` runs
- **THEN** both list the three names with the kinds gauge, gauge and histogram, and the units `1`, `s` and `1`

## MODIFIED Requirements

### Requirement: The row seconds histogram is declared and documented
`INSTRUMENTS` SHALL hold `devops_cli_roadmap_row_seconds` as a histogram with the unit `s` and the attributes `repo`, `row` and `result`. `docs/TELEMETRY.md` SHALL list it. One repository SHALL add at most one series for each pair of a row and a result, and the buckets SHALL add no series.

#### Scenario: The registry and the document list the histogram
- **WHEN** `uv run pre-commit run docs-check --all-files --hook-stage manual` runs
- **THEN** both list `devops_cli_roadmap_row_seconds`, and the registry gives the kind histogram and the unit `s`

#### Scenario: The series of one repository are bounded
- **WHEN** one row of a repository runs in two rounds and ends with the same result
- **THEN** the histogram holds one series with the labels `repo`, `row` and `result`, and that series holds two samples

### Requirement: A row pod module writes only a declared series

A test SHALL fail when a module below `src/devops_cli/roadmap/` or `src/devops_cli/github/` writes a series to `GLOBAL_METRICS` that `SERVICE_SERIES_NAMES` does not hold. The code of the Service process SHALL have a write of each name of `SERVICE_SERIES_NAMES`.

#### Scenario: A row pod module writes an undeclared series

- **WHEN** the guard of `tests/telemetry/test_row_pod_series.py` reads a sample module that writes a gauge which `SERVICE_SERIES_NAMES` does not hold
- **THEN** the guard gives a message with the file, the line and the name of the series

#### Scenario: The series that a row pod and the Service write

- **WHEN** the guard reads the writes of `shared_state.py` and `job_launcher.py`
- **THEN** it finds `devops_cli_service_budget_limit_requests`, `devops_cli_service_budget_spent_requests` and `devops_cli_service_job_create_refused`, and it gives no message for them

#### Scenario: The names of the Service

- **WHEN** a test reads `SERVICE_SERIES_NAMES`
- **THEN** it holds no row pod series, and the guard finds a write of each of its names in the code of the Service process

## REMOVED Requirements

### Requirement: Alternatives coverage instruments are declared
**Reason**: The scenario compared the declaration with a copy of the declaration.
**Migration**: Replaced by "The alternatives coverage instruments are declared and documented".
