# Tasks

## 1. Behavior

- [x] 1.1 Open `attempt_context()` in `refine`, `refine_judge`, and `alternatives` with separate token accounting
  - Verification: `$ uv run --no-sync pytest -n 0 tests/roadmap/refine/test_roadmap_refine_job_result.py tests/roadmap/test_roadmap_alternatives_job_result.py tests/roadmap/test_job_grade_report.py`

## 2. Verification

- [x] 2.1 Verify static gates, OpenSpec validation, and Fail-to-Pass replay
  - Verification: `$ uv run devops ci --check --no-cache --only lint,format,typecheck,docs,openspec,test-tree && uv run devops ci fail-to-pass --base origin/main`
