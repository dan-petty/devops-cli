# Delta Specification: `adr-records`

## ADDED Requirements

### Requirement: Roadmap state record consolidates ADR 0001 and ADR 0016

`docs/adr/0042-issues-labels-and-body-records-hold-roadmap-state.md` SHALL supersede `0001` and `0016` in MADR 4 form within 1,000 body words, 10 title words, 60 slug characters, and the freed alternatives entry-token budget, restating the never-revert rule, the 2026-10-23 planner deletion, owner decision D4 (`#5482`), single-PATCH label writes with ADR `0021` rules 2-4, and deferred issue types/fields pending `#6160`.

#### Scenario: Consolidated ADR validates with bidirectional supersession and citation checks

- **WHEN** `tests/invariants/test_adr_records.py`, `tests/invariants/test_adr_superseded_citations.py`, `tests/roadmap/test_roadmap_adr.py`, and `uv run devops docs check` run
- **THEN** all checks exit 0, `docs/adr/README.md` lists ADR `0042` superseding `0001` and `0016`, both superseded records carry `status: superseded` and `superseded-by: ["0042"]`, and zero active source or test citations reference ADR `0001`, ADR `0002`, or ADR `0016`
