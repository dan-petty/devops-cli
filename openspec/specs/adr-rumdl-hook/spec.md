# adr-rumdl-hook Specification

## Purpose

Exclude frozen ADR record files from the `rumdl-check` pre-commit hook, keep the other Markdown files of `docs/adr/` checked, and check the template headings of each record after ADR 0059 with MD043.

## Requirements

### Requirement: The rumdl hook does not read an ADR record
The `rumdl-check` hook of `.pre-commit-config.yaml` MUST NOT read the record files of `docs/adr/`. The `rumdl-adr-template` hook MUST read only a record after ADR 0059.

#### Scenario: An edit of ADR 0010 passes the hook
- **WHEN** `uv run pre-commit run rumdl-check --files docs/adr/0010-openspec-is-the-spec-and-change-proposal-layer.md` runs
- **THEN** the command reports each of the two hooks as skipped and exits 0

#### Scenario: A record after ADR 0059
- **WHEN** `uv run pre-commit run rumdl-adr-template --files docs/adr/0056-tests-double-edges-and-ratchet-programs.md` runs
- **THEN** the command reads the record and exits 0

### Requirement: The hook keeps the other Markdown documents of docs/adr
The `rumdl-check` hook SHALL keep reading each Markdown file of `docs/adr/` that is not a record. The `rumdl-adr-template` hook SHALL NOT read `docs/adr/README.md`.

#### Scenario: The ADR README stays under the hook
- **WHEN** `uv run pre-commit run rumdl-check --files docs/adr/README.md` runs
- **THEN** the command reports `rumdl check` as passed, reports `rumdl check (ADR template headings)` as skipped, and exits 0

### Requirement: The accepted record keeps its body
The change MUST NOT alter the body of an accepted ADR record.

#### Scenario: The record invariant passes
- **WHEN** `uv run pytest tests/invariants/test_adr_records.py` runs
- **THEN** the run passes with no failed test

### Requirement: The template hook holds the headings of a record after ADR 0059
The `rumdl-adr-template` hook SHALL check each record after ADR 0059 with MD043 and the configuration `.rumdl-adr.toml`. It SHALL require the headings of the template, in the order of the template, and SHALL allow the sections that the template makes optional.

#### Scenario: Each record after ADR 0059 keeps the headings
- **WHEN** `uv run pre-commit run rumdl-adr-template --all-files` runs
- **THEN** the command exits 0

#### Scenario: A renamed heading fails
- **WHEN** a record after ADR 0059 holds `## Options` in place of `## Considered Options`, and `uv run pre-commit run rumdl-adr-template --files <record>` runs
- **THEN** the command fails with MD043

#### Scenario: The optional sections pass
- **WHEN** a record after ADR 0059 holds `## Leaving the Tool` between `### Confirmation` and `## More Information`, and `## Status History` after `## More Information`, and `uv run pre-commit run rumdl-adr-template --files <record>` runs
- **THEN** the command exits 0
