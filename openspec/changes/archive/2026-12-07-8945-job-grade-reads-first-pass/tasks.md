# Tasks

## 1. Behavior

- [x] 1.1 Add failing tests and update recorded `FIRST_PASSES` mocks/fixtures (#8945)
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest tests/roadmap/test_job_grade_report.py tests/roadmap/test_jev_job_result.py tests/roadmap/test_job_grade_code_review.py tests/roadmap/steps/test_roadmap_step_grade_check.py -q`
- [x] 1.2 Remove `FIRST_PASS_LIMITS`/`_first_pass_limits`/`_FIRST_PASS_COUNTS` and read `first_pass` from result lines across workflow, engine, drafted, and grade-check queries
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest tests/roadmap/test_job_grade_report.py tests/roadmap/test_jev_job_result.py tests/roadmap/test_job_grade_code_review.py tests/roadmap/steps/test_roadmap_step_grade_check.py -q`

## 2. Documents

- [x] 2.1 Update `eval_grades` help text, `docs/roadmap/job-success.md`, generated `docs/commands/roadmap.md`, and OpenSpec deltas (`jev-job-result-line`, `roadmap-job-grades`)
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run devops docs generate && git diff --exit-code docs/ && UV_COMPILE_BYTECODE=0 make lint`
