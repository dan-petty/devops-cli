# Proposal: #8434

## Why
`recorded_check_in` in `src/devops_cli/roadmap/stage/stage_job.py` has no caller anywhere in `src/`. Only stage test files import it, leaving dead helper code and unused logger setup in production code.

## What Changes
- Remove `recorded_check_in`, its `__all__` export, and the now-unused `logger` setup from `src/devops_cli/roadmap/stage/stage_job.py`.
- Update the four stage test modules (`tests/roadmap/stage/test_roadmap_stage_job_entry.py`, `test_roadmap_stage_prepare_ends.py`, `test_roadmap_stage_publish.py`, `test_roadmap_stage_submit.py`) to inspect `StageRecordKey.JOB_RESULT` on `item.job_record` directly with `JobCheckIn.model_validate_json`, delete the test that existed only for malformed `recorded_check_in` logging, and assert `recorded_check_in` is absent from `stage_job` and `__all__`.

## Capabilities
- Pure dead-code removal chore (`skip_specs: true`), no CLI/schema/spec behavior change.

## Impact
- Removes unused helper code while keeping full check-in validation via `JobCheckIn.model_validate_json`.

## Feasibility
Confirmed by `git grep -n recorded_check_in` showing no `src/` callers.

## Existing Tool Considered
The alternatives check in issue `#8434` gives verdict `not-applicable` (chore, no model call, no tool needed beyond `git grep` and `pytest`).
