# Tasks

## 1. Behavior

Kind: behavior. Code.

- [x] 1.1 Test and fix the stop line of the watch row and the grade report (#8183)
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_watch_row.py tests/roadmap/test_job_grade_report.py`
- [x] 1.2 Test and fix the error line of a refine round that a refused key ends (#8184)
  - Verification: `$ uv run pytest -n 4 tests/roadmap/refine/test_roadmap_refine_job_result.py`
- [x] 1.3 Test and fix the class of a fix-checks Job that a provider error ends (#8188)
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_fix_checks.py tests/roadmap/test_roadmap_fix_checks_row.py`
- [x] 1.4 Test and fix `plan_calls` and the log lines of the stage agent phase (#8205)
  - Verification: `$ uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_publish.py tests/roadmap/stage/test_roadmap_stage_agent_phase.py`

## 2. Documents

- [x] 2.1 Correct the rows of `docs/roadmap/job-success.md`
  - Verification: `$ uv run devops docs check`
