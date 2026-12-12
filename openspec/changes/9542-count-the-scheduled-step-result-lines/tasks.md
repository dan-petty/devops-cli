# Tasks

## 1. The selector reads the container main

Kind: behavior. Reads: `src/devops_cli/roadmap/job_grade_report.py`, `tests/roadmap/test_job_grade_report.py`, `tests/support/roadmap_job_grades.py`. Changes: the same three files, the recording rules and the dashboard.

- [x] 1.1 Write the failing test that a `grade_check` and a `pages_health` line in the container `main` count once each, and that a copy in `agent` and in `runner` does not count
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_job_grade_report.py`
- [x] 1.2 Add `main` to `RESULT_LINE_SELECTOR`, to the six recording rules and to the twelve result-line queries of the dashboard, and add a test that ties them to the constant
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_job_grade_report.py`

## 2. Documents

- [x] 2.1 Update `docs/roadmap/job-success.md`, the table rows of `job_result.py` and the comment of the constant, then regenerate the generated pages
  - Verification: `$ uv run devops docs generate && uv run devops docs check`
