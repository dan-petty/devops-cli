# Tasks

## 1. Behavior

- [x] 1.1 Write failing catalogue coverage, AST cut-constant, and fail-back test updates in `tests/roadmap/test_roadmap_decision_table.py` and `tests/roadmap/test_roadmap_decision_step.py`
  - Verification: `pytest tests/roadmap/test_roadmap_decision_table.py tests/roadmap/test_roadmap_decision_step.py`
- [x] 1.2 Author `docs/adr/0044-the-decision-model-holds-rules-and-a-resolver-chain.md`, supersede ADR 0019 and ADR 0020, update ADR index and `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS` comment, create `docs/roadmap/decision-points.md`, and move all active ADR 0019/0020 citations to ADR 0044
  - Verification: `pytest tests/invariants/test_adr_records.py tests/invariants/test_adr_superseded_citations.py tests/roadmap/test_roadmap_decision_table.py tests/roadmap/test_roadmap_decision_step.py tests/roadmap/test_roadmap_alternatives.py tests/roadmap/test_roadmap_limit_classes.py tests/roadmap/test_roadmap_adr.py`

## 2. Documents

- [x] 2.1 Sync `docs/adr/README.md` via `devops docs generate` and run `devops docs check`
  - Verification: `uv run --no-sync devops docs check`
