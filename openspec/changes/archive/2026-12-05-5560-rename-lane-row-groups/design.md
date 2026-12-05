# Design

## Decisions

1. **Direct rename without aliases**: Rename `STATUS_LANE_ROWS` -> `NO_MODEL_ROWS`, `TRIAGE_LANE_ROWS` -> `INTAKE_ROWS`, and `MODEL_LANE_ROWS` -> `MODEL_ROWS` across `src/devops_cli/roadmap/run.py` and all tests without keeping deprecated aliases so `git grep _LANE_ROWS -- src tests` returns nothing.
2. **Due-table order wording in specs and docs**: Rewrite references to the removed status/triage/model lanes in active `openspec/specs/` and `docs/roadmap/stage.md` to name the due table row groups (`NO_MODEL_ROWS`, `INTAKE_ROWS`, `MODEL_ROWS`) and individual row lanes, while leaving historical ADRs (`docs/adr/`) unchanged as archival records.
3. **Row lane names in Prometheus fixture**: Update `tests/fixtures/prometheus_rules/roadmap_service_tests.yaml` to use emitted row names (`lane="refine"`, `lane="metrics"`, `lane="implement"`).
