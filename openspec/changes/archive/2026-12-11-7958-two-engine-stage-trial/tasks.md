# Tasks: #7958

## 1. Per-Engine Infra Share Column
- [x] 1.1 Write failing test `test_per_engine_table_shows_infra_share_column` in `tests/roadmap/test_job_grade_report.py`.
- [x] 1.2 Add `grades_column_infra` and `_ratio_text(entry.infra_share)` to `_engine_section` in `src/devops_cli/roadmap/job_grade_report.py`.

## 2. Stage Trial ConfigMap
- [x] 2.1 Set `engine_share: 50` under `roadmap.stage` in `k8s/devops/configmap.yaml` without setting `engine: kilo`.
- [x] 2.2 Run `pytest`, `ruff`, `mypy`, and `pre-commit run --files k8s/devops/configmap.yaml`.
