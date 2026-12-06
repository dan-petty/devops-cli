# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for `log_job_line`, `logging.lastResort` inside `job_lines_to_stderr`, skipped-item JSON output in `implement --phase publish`, and JSON errors in `fix-checks` and `fix-conflict`.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_job_result.py tests/telemetry/test_telemetry_logging_bridge.py tests/commands/test_roadmap_implement_phases.py tests/commands/test_roadmap_step_fix_checks.py tests/commands/test_roadmap_step_fix_conflict.py`
- [x] 1.2 Implement `log_job_line` and JSON `logging.lastResort` in `job_result.py`, wrap the commands in `job_lines_to_stderr`, and switch the status/error prints to `log_job_line`.
  - Verification: `$ uv run pytest -n 0 -q tests/roadmap/test_job_result.py tests/telemetry/test_telemetry_logging_bridge.py tests/commands/test_roadmap_implement_phases.py tests/commands/test_roadmap_step_fix_checks.py tests/commands/test_roadmap_step_fix_conflict.py tests/roadmap/implement/test_roadmap_implement_phases.py`

## 2. Documents

- [x] 2.1 Update `log-records` OpenSpec requirements and verify with `make lint` and strict OpenSpec validation.
  - Verification: `$ make lint && uv run devops openspec validate --all --strict`
