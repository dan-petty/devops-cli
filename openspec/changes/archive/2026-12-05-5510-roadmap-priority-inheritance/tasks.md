# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for P0/P1 transitive chains (1-3 links), no lowering, person-lower suppression, new source re-raise, cycle typed stop, `--dry-run`, record/comment/P0 inflow, and sweep registration
  - Verification: `$ uv run pytest -n 0 tests/roadmap/steps/test_roadmap_step_inherit.py`
- [x] 1.2 Implement `steps/inherit.py`, `InheritRecordKey`, `commands/roadmap_step_inherit.py`, `ROADMAP_P0_INFLOW_TOTAL`, and `STATUS_LANE_ROWS` registration
  - Verification: `$ uv run pytest -n 0 tests/roadmap/steps/test_roadmap_step_inherit.py tests/roadmap/test_roadmap_status_rows.py tests/telemetry/test_roadmap_row_seconds.py tests/roadmap/test_roadmap_run_webhook_keys.py`

## 2. Documents

- [x] 2.1 Update `docs/ROADMAP_WORKFLOW.md`, regenerate CLI and telemetry reference docs, and pass `make lint`
  - Verification: `$ make lint`
