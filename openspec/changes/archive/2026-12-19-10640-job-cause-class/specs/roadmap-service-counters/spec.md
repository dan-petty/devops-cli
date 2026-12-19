## ADDED Requirements

### Requirement: The job counter carries the failure class of an error
The counter `devops_cli_service_jobs_total` SHALL carry the label `class`. A job that ended in error SHALL count the value of its failure class, as `CLASS_BY_EXCEPTION` gives it for a `DevOpsCLIError`, and `ci_infra` for any other exception. A success, a stop and a hold SHALL count `none`. The Service SHALL start each label set that these rules give at zero.

#### Scenario: Network failure of a row
- **WHEN** The test `test_a_row_counts_its_severity_beside_its_result` in `tests/roadmap/test_roadmap_run_job_counts.py` runs a row that raises `GitNetworkError`
- **THEN** the row counts one job with result `error`, severity `handled_error` and class `network`

#### Scenario: Seeded label sets
- **WHEN** The test `test_jobs_total_carries_row_label` in `tests/telemetry/test_service_counter_series.py` reads the series at start
- **THEN** each label set holds `class`, and a success holds `none`
