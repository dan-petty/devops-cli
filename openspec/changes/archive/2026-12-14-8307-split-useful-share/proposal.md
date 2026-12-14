# Proposal

## Why

The roadmap pipeline dashboard shows the 7-day useful share only for the `resolve` row via `devops_cli_roadmap_resolve_useful_total`. The `split` row has no useful count, so the dashboard cannot show its share.

## What Changes

- Rename `devops_cli_roadmap_resolve_useful_total` to `devops_cli_roadmap_row_useful_total` (labels `row` and `useful`), counting resolve items with `row="resolve"`.
- Generalize `measure_useful` (`src/devops_cli/roadmap/resolve_measure.py`) with a shared 7-day window (`CONST_ROADMAP_USEFUL_DAYS`) to measure `UsefulRow.RESOLVE` and `UsefulRow.SPLIT`.
- Add `SplitRecordKey.USEFUL` (`split.useful`) and call `measure_useful(..., row=UsefulRow.SPLIT)` from `run_split` when `plan_only=False`. A split item is useful when at least one part gets a Status label other than `status/new`, or closes, within 7 days of `split.filed_at`.
- Update the `Steward useful share` panel in `k8s/devops/dashboards/roadmap-pipeline.json` to read `devops_cli_roadmap_row_useful_total` with `sum by (row)` and `legendFormat: "{{row}}"`, and update its query test in `tests/fixtures/dashboard_queries/roadmap-pipeline.yaml`.
- Regenerate `docs/TELEMETRY.md`.

## Capabilities

### Modified Capabilities

- `roadmap-resolve`: rename the useful-share counter in the "Useful share of answers" requirement to `devops_cli_roadmap_row_useful_total` with `row="resolve"`.

## Impact

- Code: `src/devops_cli/config/constants.py`, `src/devops_cli/telemetry/instruments.py`, `src/devops_cli/roadmap/stores/store.py`, `src/devops_cli/roadmap/resolve_measure.py`, `src/devops_cli/roadmap/split/split.py`.
- Dashboard & fixtures: `k8s/devops/dashboards/roadmap-pipeline.json`, `tests/fixtures/dashboard_queries/roadmap-pipeline.yaml`.
- Tests: `tests/roadmap/test_roadmap_row_useful.py`, `tests/roadmap/test_roadmap_limit_classes.py`.
- Docs: `docs/TELEMETRY.md`.

## Existing Tool Considered

Uses the project's OpenTelemetry counter (`src/devops_cli/telemetry/instruments.py`) and Grafana `stat` panel; no open tool computes a 7-day useful share from GitHub sub-issue Status label events. Estimated cost: ~15k tokens and 0.5 day.
