# Tasks

## 1. Counter and shared useful-share measure

- [x] 1.1 Rename `CONST_ROADMAP_RESOLVE_USEFUL_DAYS` to `CONST_ROADMAP_USEFUL_DAYS`, rename `ROADMAP_RESOLVE_USEFUL_TOTAL` to `ROADMAP_ROW_USEFUL_TOTAL` (`devops_cli_roadmap_row_useful_total`), and add `SplitRecordKey.USEFUL`.
- [x] 1.2 Generalize `measure_useful` in `src/devops_cli/roadmap/resolve_measure.py` for `UsefulRow.RESOLVE` and `UsefulRow.SPLIT`, and call it from `run_split` when `plan_only=False`.
- [x] 1.3 Add unit tests in `tests/roadmap/test_roadmap_row_useful.py` covering both rows, part status/close rules, 7-day window, `--plan`, and shared helper wiring.

## 2. Dashboard, query fixture, telemetry docs, and spec delta

- [x] 2.1 Update `Steward useful share` in `k8s/devops/dashboards/roadmap-pipeline.json` to query `devops_cli_roadmap_row_useful_total` with `sum by (row)` and `legendFormat: "{{row}}"`.
- [x] 2.2 Update `tests/fixtures/dashboard_queries/roadmap-pipeline.yaml` to test `job: roadmap-resolve|roadmap-service` with 0.75 for `resolve` and 0.5 for `split`.
- [x] 2.3 Regenerate `docs/TELEMETRY.md`, verify `devops grafana dashboards lint`, `pytest`, and `devops docs check`, and archive this change.
