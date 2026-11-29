# Tasks

## 1. Behavior

- [x] 1.1 Record `body_hash` on `refine_judge` result lines and resolve verdict outcomes
  - Verification: `$ uv run --no-sync pytest -n 0 tests/roadmap/refine/test_roadmap_refine_job_result.py tests/roadmap/test_judge_verdict.py`
- [x] 1.2 Score `refine_judge` by held verdicts, exclude open verdicts from the ratio, and render `approved=` / `refused=` counts
  - Verification: `$ uv run --no-sync pytest -n 0 tests/roadmap/test_judge_verdict.py tests/roadmap/test_job_grade_report.py tests/roadmap/test_job_grade.py`

## 2. Documents

- [x] 2.1 Update `docs/roadmap/job-success.md` and test the `refine_judge` row
  - Verification: `$ uv run devops ci docs && uv run --no-sync pytest -n 0 tests/docs/test_docs_inventory.py`
