# Delta for roadmap-job-grades

## ADDED Requirements

### Requirement: Per-engine infrastructure share column
The per-engine grade table SHALL show the infrastructure share of each engine in a column labeled by `grades_column_infra`.

#### Scenario: Kilo infrastructure share
- **WHEN** a `LokiFake` serves stage result lines of the `coder` and `kilo` engines to `render_grade_report` in `tests/roadmap/test_job_grade_report.py`, and 2 of the 10 `kilo` lines have `infra=true`
- **THEN** the rendered per-engine table shows `0.20` in the `Infra` column of the `kilo` row

### Requirement: Stage engine share manifest
`k8s/devops/configmap.yaml` SHALL set `roadmap.stage.engine_share` to `50` under `roadmap.stage` and SHALL NOT set `roadmap.stage.engine` to `kilo`.

#### Scenario: ConfigMap manifest validation
- **WHEN** `uv run pre-commit run --files k8s/devops/configmap.yaml` runs
- **THEN** the command exits 0 and every hook passes
