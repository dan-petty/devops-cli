# Proposal: 5560-rename-lane-row-groups

## Why

After #5553 and #4559, each due-table row runs in its own lane under `service.lanes`, and stage runs in a stage Job. The removed status, triage, and model lanes no longer exist, but `STATUS_LANE_ROWS`, `TRIAGE_LANE_ROWS`, and `MODEL_LANE_ROWS` in `src/devops_cli/roadmap/run.py` and several specs, docs, and Prometheus fixtures still name them (#5560).

## What changes

- Rename `STATUS_LANE_ROWS` -> `NO_MODEL_ROWS`, `TRIAGE_LANE_ROWS` -> `INTAKE_ROWS`, and `MODEL_LANE_ROWS` -> `MODEL_ROWS` in `src/devops_cli/roadmap/run.py`, its `__all__`, docstrings, and all tests importing them.
- Remove references to the removed status lane, triage lane, and model lane from `src/devops_cli/roadmap/run.py`, `src/devops_cli/server/counter_series.py`, active `docs/`, and `openspec/specs/`.
- Update `tests/fixtures/prometheus_rules/roadmap_service_tests.yaml` to use row lane labels (`lane="refine"`, `lane="metrics"`, `lane="implement"`) instead of `lane="model"` / `lane="status"`.
- Add invariant test verifying zero `_LANE_ROWS` identifiers in `src`/`tests` and updated Prometheus fixture lane labels.

## Impact

- `src/devops_cli/roadmap/run.py`
- 20 test modules importing row-group constants
- `tests/fixtures/prometheus_rules/roadmap_service_tests.yaml`
- `docs/roadmap/stage.md` and 12 active `openspec/specs/*/spec.md` files
