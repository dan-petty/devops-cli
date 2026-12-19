# service-job-results Specification

## Purpose

Define the `result` of a roadmap job and of a worker round, so the error rate shows real failures and not an outage of the shared state.

## Requirements

### Requirement: A shared-state outage is held
A roadmap job that ends with `SharedStateUnavailableError` SHALL count the result `held` in the jobs counter and in the row seconds, and not `error`. A round of a worker that ends with it SHALL have the result `held` and SHALL count no round failure. The pause of the lane SHALL NOT change.

#### Scenario: Row ended by a Valkey outage
- **WHEN** The test `test_a_row_that_a_shared_state_outage_ends_counts_as_held_and_not_as_error` in `tests/roadmap/test_roadmap_run_job_counts.py` runs a row that raises `SharedStateUnavailableError`
- **THEN** the jobs counter has one count of `held` and none of `error` for the row
