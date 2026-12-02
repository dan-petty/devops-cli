# adr-rumdl-hook Specification

## Purpose

Exclude frozen accepted ADR record files from the `rumdl-check` pre-commit hook while keeping other Markdown files in `docs/adr/` checked.

## Requirements

### Requirement: The rumdl hook does not read an ADR record
The `rumdl-check` hook of `.pre-commit-config.yaml` MUST NOT read the record files of `docs/adr/`.

#### Scenario: An edit of ADR 0010 passes the hook
- **WHEN** `uv run pre-commit run rumdl-check --files docs/adr/0010-openspec-is-the-spec-and-change-proposal-layer.md` runs
- **THEN** the command reports the hook as skipped and exits 0

### Requirement: The hook keeps the other Markdown documents of docs/adr
The `rumdl-check` hook SHALL keep reading each Markdown file of `docs/adr/` that is not a record.

#### Scenario: The ADR README stays under the hook
- **WHEN** `uv run pre-commit run rumdl-check --files docs/adr/README.md` runs
- **THEN** the command reports the hook as passed and exits 0

### Requirement: The accepted record keeps its body
The change MUST NOT alter the body of an accepted ADR record.

#### Scenario: The record invariant passes
- **WHEN** `uv run pytest tests/invariants/test_adr_records.py` runs
- **THEN** the run passes with no failed test
