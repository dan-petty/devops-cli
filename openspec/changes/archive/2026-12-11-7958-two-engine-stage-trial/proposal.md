# Proposal: #7958

## Why
The stage job runs only the Coder engine, so the project has no measured live comparison with the Kilo engine. #7269 delivered the Kilo adapter, the `engine=` result field, and the two stage settings (`roadmap.stage.engine` and `roadmap.stage.engine_share`), while the per-engine grade table in `devops roadmap eval grades` omitted the `Infra` column even though `EngineGrade.infra_share` was already computed.

## What Changes
- Add the `Infra` column (`grades_column_infra`, showing `_ratio_text(entry.infra_share)`) to `_engine_section` in `src/devops_cli/roadmap/job_grade_report.py`.
- Set `engine_share: 50` under `roadmap.stage` in `k8s/devops/configmap.yaml`, keeping `roadmap.stage.engine` at its default `coder` so both engines run in the same days.
- Add a regression test in `tests/roadmap/test_job_grade_report.py` verifying that `LokiFake` stage result lines for `coder` and `kilo` (2 of 10 `kilo` lines with `infra=true`) render `0.20` in the `Infra` column of the `kilo` row.

## Capabilities

### Modified Capabilities
- `roadmap-job-grades`: Display the `Infra` infrastructure-share column in the per-engine grade table and configure `roadmap.stage.engine_share: 50` in `k8s/devops/configmap.yaml` for the live two-engine stage trial.

## Impact
- **Cluster Configuration**: Argo CD syncs `k8s/devops/configmap.yaml` at the next release so ~50% of stage attempts route to Kilo while Coder continues running the remaining ~50%.
- **Operator Visibility**: `devops roadmap eval grades` shows each engine's infrastructure cut share alongside its grade, success ratio, first passes, builds, and efficiency metrics.

## Feasibility
Verified against `src/devops_cli/roadmap/job_grade_report.py` (`EngineGrade.infra_share`, `_engine_section`), `src/devops_cli/roadmap/stage/stage_engine.py` (`select_stage_engine`), and `k8s/devops/configmap.yaml`.

## Existing Tool Considered
The alternatives check of 2026-12-10 recorded verdict `in-use` for the Kilo CLI (`github.com/Kilo-Org/kilocode`, MIT), whose stage adapter was delivered in #7269. This change adds only the missing `Infra` column to `devops roadmap eval grades` and sets `engine_share: 50` in the cluster ConfigMap.
