# Tasks

## 1. Write ADR 0042, supersede ADR 0001 and ADR 0016, and update citations

Kind: other.

- [x] 1.1 Write `docs/adr/0042-issues-labels-and-body-records-hold-roadmap-state.md`, mark ADR `0001` and ADR `0016` superseded with bidirectional links and `Status History` lines, update `docs/adr/README.md` via `devops docs generate`, and verify all ADR invariants pass.
  - Verification: `uv run pytest -n 0 tests/invariants/test_adr_records.py tests/roadmap/test_roadmap_adr.py`
- [x] 1.2 Update all active citations of ADR `0001` and ADR `0016` across `src/`, `tests/`, and `docs/` to cite `ADR 0042`, skip frozen historical `tests/fixtures/` in `tests/invariants/test_adr_superseded_citations.py`, and run documentation and CI gates.
  - Verification: `uv run pytest -n 0 tests/invariants/test_adr_superseded_citations.py`
