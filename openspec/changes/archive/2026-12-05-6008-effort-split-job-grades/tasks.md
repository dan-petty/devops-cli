# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for `effort=` on `stage`/`implement` result lines and `--by effort` grade reporting
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_job_result.py tests/roadmap/test_job_grade_report.py tests/commands/test_roadmap_eval_grades.py`
- [x] 1.2 Implement `effort=` emission in `job_result.py`, `stage`, `implement`, and `watch_row`, and `--by effort` in `job_grade_report.py` and `roadmap_eval_grades.py`
  - Verification: `$ uv run pytest tests/roadmap/test_job_result.py tests/roadmap/stage/test_roadmap_stage_job_entry.py tests/roadmap/implement/test_roadmap_implement_submit.py tests/roadmap/test_job_grade_report.py tests/commands/test_roadmap_eval_grades.py`

## 2. Documents

- [x] 2.1 Update `docs/roadmap/job-success.md` for `effort=` and `--by effort`
  - Verification: `$ make lint && uv run devops docs check`
