# Tasks

## 1. Behavior

- [x] 1.1 Add `<job>.attempts` record keys and checkout increment/reset helpers
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest -n 4 tests/roadmap/test_checkout.py`
- [x] 1.2 Propagate attempt counts to stage, implement, refine, alternatives, intake, and row-retry result logs and job grades
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest -n 4 tests/roadmap/test_job_result.py tests/roadmap/test_fix_checks_row.py`

## 2. Documents

- [x] 2.1 Regenerate job-success documentation and verify docs check
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run devops docs check`
