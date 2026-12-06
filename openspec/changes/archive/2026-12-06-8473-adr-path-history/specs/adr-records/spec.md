## ADDED Requirements

### Requirement: Guard moved or deleted paths named by accepted ADRs

The repository SHALL provide the `adr-path-history` pre-commit hook on `pre-commit` and `manual` stages (backed by `devops_cli.docs.adr_path_history`) that fails when a change moves or deletes a code-span path present at the base revision and named in the body of an accepted ADR (`status: accepted`) unless the change adds a non-empty line under that ADR's `## Status History` heading. Paths already absent at the base revision and records that are not `accepted` SHALL pass, `--base` and `GITHUB_BASE_REF` SHALL compare commit ranges, and `docs/adr/README.md` SHALL name `adr-path-history` at the `Status History` rule.

#### Scenario: Rename or deletion without Status History fails while added Status History or pre-existing missing path passes

- **WHEN** a change renames or deletes a code-span path named in an accepted ADR body
- **THEN** `adr-path-history` exits `1` naming the ADR and path if no line is added under `## Status History`, exits `0` when a line is added under `## Status History`, and exits `0` for paths absent at the base revision or non-accepted records
