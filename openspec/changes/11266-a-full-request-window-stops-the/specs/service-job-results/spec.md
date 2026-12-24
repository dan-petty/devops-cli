## ADDED Requirements

### Requirement: A row deferred by the request windows is held
A roadmap job that ends with `RequestWindowWaitTimeout`, or with a group whose members are all this error, SHALL count the result `held` in the jobs counter and in the row seconds, and not `error`. The round SHALL count no failure of the job.

#### Scenario: A row ended by the wait limit
- **WHEN** `test_a_row_that_raises_adds_a_row_seconds_sample_with_the_result_of_its_error` in `tests/telemetry/test_roadmap_row_seconds.py` runs a row that raises `RequestWindowWaitTimeout`
- **THEN** the sample of the row has the result `held`
