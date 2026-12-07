# Tasks

## 1. The Job name in unit (behavior)

- [x] 1.1 Write the failing assertions: the result line of the implement, fix-checks and fix-conflict Job holds `unit=<Job name>`, and so do the lines of a stage Job (attempt lines, deadline end, the Service line of a Job that left none).
  - Verification: `$ uv run pytest tests/roadmap/implement/test_roadmap_implement_submit.py tests/roadmap/test_roadmap_fix_checks_row.py tests/roadmap/test_roadmap_watch_fix_conflict.py tests/roadmap/stage -q`
- [x] 1.2 Pass the Job name as `unit` from `_report`, `_log_reported_job`, `check_in`, `deadline_end`, `stage_error_end` and `finish_stage_job`, and let `emit_stage_results`, `log_stage_attempts` and `_log_attempts` take it.
  - Verification: `$ uv run pytest tests/roadmap/implement tests/roadmap/stage tests/roadmap/test_job_result.py tests/roadmap/test_roadmap_result_pipeline_unit.py -q`
- [x] 1.3 A job that runs only in the Service process keeps `unit=-`: the existing test `test_every_roadmap_job_logs_pipeline_and_unit` holds it.
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_result_pipeline_unit.py -q`

## 2. The documents (documents)

- [x] 2.1 Add the requirement to the capability `roadmap-service-logs` and validate the change.
  - Verification: `$ uv run devops openspec validate 6260-job-name-in-unit --strict`

Pending an agent: after the release, quote one result line each of a stage Job, an implement Job and a fix-checks Job from `kubectl logs deploy/roadmap-service` in a comment on #6260 (lines of a public repository only).
