# Specification: `merge-gate-adr`

## Purpose

Consolidates the authoritative merge-gate and pre-push policy into ADR 0043, supersedes ADR 0004 and ADR 0014 with two-way links, records App-key placement in `SECURITY.md`, and updates workflow and documentation citations.

## ADDED Requirements

### Requirement: Merge-gate ADR supersedes ADR 0004 and ADR 0014

ADR 0043 SHALL supersede ADR 0004 and ADR 0014 with bidirectional front-matter links, `SECURITY.md` rule 18 SHALL define roadmap and release App-key placement, and `.github/workflows/` SHALL cite no superseded merge-gate ADR.

#### Scenario: ADR invariants and citation checks pass

- **WHEN** `pytest` runs `tests/invariants/test_adr_records.py`, `tests/invariants/test_adr_superseded_citations.py`, `tests/invariants/test_workflow_contracts.py`, and `tests/roadmap/test_roadmap_adr.py`
- **THEN** all checks pass with zero broken links, zero body-hash errors, and zero superseded ADR citations in code, tests, or workflows
