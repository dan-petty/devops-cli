# roadmap-due-table-naming Specification

## Purpose

Ensure roadmap due-table row groups use row-based names (`NO_MODEL_ROWS`, `INTAKE_ROWS`, `MODEL_ROWS`) rather than removed lane names (#5560).

## Requirements

### Requirement: Row groups use row-based names without removed lane references
`src/devops_cli/roadmap/run.py`, its callers and tests, active specifications, documentation, and Prometheus test fixtures SHALL name row groups by what they hold (`NO_MODEL_ROWS`, `INTAKE_ROWS`, `MODEL_ROWS`) and individual row lanes (`refine`, `metrics`) rather than removed lane names (`STATUS_LANE_ROWS`, `TRIAGE_LANE_ROWS`, `MODEL_LANE_ROWS`, or the two-word lane phrases for `status`, `triage`, or `model`).

#### Scenario: Invariant check confirms no `_LANE_ROWS` or removed lane references
- **WHEN** `tests/invariants/test_no_removed_lane_names.py` scans source, tests, active specs, docs, and `roadmap_service_tests.yaml`
- **THEN** zero `_LANE_ROWS` identifiers or removed-lane phrases remain
