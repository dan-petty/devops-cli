## MODIFIED Requirements

### Requirement: Guard moved or deleted paths named by accepted ADRs

The `adr-path-history` pre-commit hook (`pre-commit` and `manual` stages) SHALL fail when a change moves or deletes a code-span path present at the base revision in an accepted ADR body without adding a line under `## Status History`, SHALL read all ADR blobs for a revision in a single `git cat-file --batch` subprocess rather than one `git show` per ADR, and `docs/adr/README.md` SHALL name `adr-path-history` at that rule.

#### Scenario: Rename or deletion without Status History fails while added Status History or pre-existing missing path passes

- **WHEN** a change renames or deletes a code-span path named in an accepted ADR body
- **THEN** `adr-path-history` exits `1` naming the ADR and path if no line is added under `## Status History`, exits `0` when a line is added under `## Status History`, and exits `0` for paths absent at the base revision or non-accepted records

#### Scenario: Commit range comparisons and README reference validate

- **WHEN** `adr-path-history` runs with `--base` or `GITHUB_BASE_REF`, or `tests/invariants/test_adr_records.py` runs
- **THEN** commit ranges are compared against `HEAD`, and `docs/adr/README.md` names `adr-path-history` at the `## Status History` rule

#### Scenario: Revision ADR reads use one batch Git subprocess

- **WHEN** `adr_path_history_problems` reads multiple ADR files at a revision
- **THEN** it invokes `git cat-file --batch` once per revision instead of one `git show` per ADR file
