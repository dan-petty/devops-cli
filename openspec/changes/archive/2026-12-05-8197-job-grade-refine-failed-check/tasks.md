# Tasks

## 1. Tests and Query/Report Implementation

- [x] 1.1 Write failing tests in `tests/roadmap/test_job_grade_report.py` for `GradeQueryKind.FAILED_CHECKS` and `refine` `failed_checks` parsing and rendering (`class=none` + `class=form_check`)
  - Verification: `$ unset VIRTUAL_ENV && uv run pytest -n 0 tests/roadmap/test_job_grade_report.py -k failed_check`
- [x] 1.2 Add `GradeQueryKind.FAILED_CHECKS`, `FailedCheckCount`, `WorkflowGrade.failed_checks`, `_failed_checks`, `grades_failed_checks` message, and render formatting
  - Verification: `$ unset VIRTUAL_ENV && uv run pytest -n 0 tests/roadmap/test_job_grade_report.py tests/commands/test_roadmap_eval_grades.py`

## 2. Dashboard, Docs, and Validation

- [x] 2.1 Add `Refine: failed checks (7 d)` panel to `k8s/devops/dashboards/roadmap-service-telemetry.json` and update `docs/roadmap/job-success.md`
  - Verification: `$ unset VIRTUAL_ENV && uv run pytest -n 0 tests/grafana/test_grafana_dashboards.py && uv run devops docs check`
- [x] 2.2 Validate OpenSpec strictly, run `ruff`, `mypy`, `kubeconform`, and archive `8197-job-grade-refine-failed-check`
  - Verification: `$ unset VIRTUAL_ENV && uv run openspec validate 8197-job-grade-refine-failed-check --strict && uv run ruff check src/ tests/ && uv run mypy src/devops_cli/roadmap/job_grade_report.py`
