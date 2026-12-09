# docs-audit-claims Specification

## Purpose

Deterministic audit of documented commands, paths, and source identifiers across OpenSpec specs, accepted ADRs, READMEs, and guides during `docs-audit`.

## Requirements

### Requirement: Spec and ADR claim findings emit feat groups
`collect_claim_groups` SHALL report one `feat` group (`FindingCategory.MISSING_FUNCTIONALITY`) per OpenSpec spec (`openspec/specs/**/spec.md`) or accepted ADR (`docs/adr/[0-9]*.md` with `status: accepted`) that claims a missing `devops` command, path, or identifier, and SHALL report zero findings for valid claims or prose-only text.

#### Scenario: Missing command in spec and missing identifier in accepted ADR
- **WHEN** an OpenSpec requirement names `devops foo bar` *(example)* or an accepted ADR names `MAX_RETRIES` absent from tracked sources
- **THEN** `run_docs_audit` emits one `feat` group naming the spec requirement or ADR line with build and delta/update fixes

### Requirement: Guide and README missing claims emit docs groups
`collect_claim_groups` SHALL report one `docs` group per README or guide whose code span names a missing path, unknown `devops` command, or identifier absent from tracked non-document source files, while dry-run performs zero requests or tool calls.

#### Scenario: Guide missing path or identifier vs present source symbol
- **WHEN** `README.md` names missing `src/missing.py` or a guide names missing `MAX_RETRIES` alongside present `MAX_WORKERS` in `src/app.py`
- **THEN** `run_docs_audit` reports the missing path or identifier line as a `docs` group and reports zero findings for `MAX_WORKERS`
