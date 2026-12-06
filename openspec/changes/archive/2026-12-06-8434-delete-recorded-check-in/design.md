# Design

## Decisions
- **Direct `JobCheckIn.model_validate_json` in tests**: Instead of introducing another test helper wrapper for reading `stage.job_result`, tests read `item.job_record.get(StageRecordKey.JOB_RESULT)` and validate via `JobCheckIn.model_validate_json`, matching how `check_in` encodes the field.
- **Drop single-purpose invalid-JSON warning test**: Remove `test_a_job_result_that_is_no_check_in_reads_as_none` (which tested only `recorded_check_in`'s swallowed `ValueError` warning) and add an explicit surface check verifying `recorded_check_in` is absent from `stage_job` and `stage_job.__all__`.

## Rejected alternatives
- **Keep `recorded_check_in` inside `stage_job.py` or move it to `tests/support/`**: Unnecessary indirection when tests can validate `item.job_record[StageRecordKey.JOB_RESULT]` directly with `JobCheckIn`.
