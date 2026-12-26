# Tasks

## 1. The date wait in the due jobs (behavior)

- [x] 1.1 Write `test_a_verdict_does_not_end_the_date_wait_in_the_due_jobs`, and see it fail
  - Verification: `$ uv run pytest -q -n 0 tests/roadmap/refine/test_roadmap_refine_wait_until.py`
- [x] 1.2 Remove the rule of the verdict from `_date_wait_active`
  - Verification: `$ uv run pytest -q -n 2 tests/roadmap/refine/test_roadmap_refine_wait_until.py tests/roadmap/test_due_jobs.py tests/roadmap/test_roadmap_stalled_date_wait.py`
