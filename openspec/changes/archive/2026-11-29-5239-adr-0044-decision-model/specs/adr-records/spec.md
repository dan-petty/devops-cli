# adr-records Specification

## ADDED Requirements

### Requirement: Decision-model record consolidates ADR 0019 and ADR 0020

`docs/adr/0044-the-decision-model-holds-rules-and-a-resolver-chain.md` SHALL supersede `0019` and `0020` in MADR 4 form within 1,000 body words, 10 title words, 60 slug characters, and the freed alternatives entry-token budget, restating rule 7 (`Jev is never the security boundary` with deterministic boundaries), rule 4 (`prior cut in shadow` only and fitted cut for `on`), `fail back to the current behavior`, hashed/count decision logs, `bars are written before the data`, and linking `docs/roadmap/decision-points.md`.

#### Scenario: Consolidated decision-model ADR validates with catalogue and citation checks

- **WHEN** `tests/invariants/test_adr_records.py`, `tests/invariants/test_adr_superseded_citations.py`, `tests/roadmap/test_roadmap_decision_table.py`, `tests/roadmap/test_roadmap_alternatives.py`, and `uv run devops docs check` run
- **THEN** all exit 0, `docs/roadmap/decision-points.md` holds every registered point with its bar, no `src/devops_cli/roadmap/` module defines a registered-point cut constant, and zero active source, test, or workflow files cite ADR 0019 or ADR 0020
