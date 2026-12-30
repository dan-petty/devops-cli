# Spec Delta

## ADDED Requirements

### Requirement: The path history hook guards the paths that accepted ADRs name

The `adr-path-history` pre-commit hook (`pre-commit` and `manual` stages) SHALL fail when a change moves or deletes a code-span path present at the base revision in an accepted ADR body without adding a line under `## Status History`, and SHALL read all ADR blobs for a revision in a single `git cat-file --batch` subprocess rather than one `git show` per ADR.

#### Scenario: Rename or deletion without Status History fails while added Status History or pre-existing missing path passes

- **WHEN** a change renames or deletes a code-span path named in an accepted ADR body
- **THEN** `adr-path-history` exits `1` naming the ADR and path if no line is added under `## Status History`, exits `0` when a line is added under `## Status History`, and exits `0` for paths absent at the base revision or non-accepted records

#### Scenario: Commit range comparisons

- **WHEN** `adr-path-history` runs with `--base` or `GITHUB_BASE_REF`
- **THEN** commit ranges are compared against `HEAD`

#### Scenario: Revision ADR reads use one batch Git subprocess

- **WHEN** `adr_path_history_problems` reads multiple ADR files at a revision
- **THEN** it invokes `git cat-file --batch` once per revision instead of one `git show` per ADR file

## MODIFIED Requirements

### Requirement: Code, tests and workflows cite the record in force
A test SHALL read each `docs/adr/*.md` front matter and SHALL fail on a superseded `ADR <number>` citation (including line-wrapped citations) across `src/`, `tests/`, `.github/`, `k8s/devops`, `k8s/README.md`, `docs/`, `openspec/specs/`, root `*.md`, and `.agents/skills` (`.py`, `.md`, `.yml`, `.yaml`, `.conf`), except per-`(path, record)` history exceptions. Archived changes, `CHANGELOG.md`, and `docs/adr/` stay excluded.

#### Scenario: A citation of a superseded record
- **WHEN** a source file cites `ADR 0003`, which is superseded
- **THEN** the test fails and names the file and the line

#### Scenario: A citation that wraps after ADR
- **WHEN** a file holds `(ADR` at the end of a line and `# 0016)` at the start of the next one, and ADR 0016 is superseded
- **THEN** the test fails and names the line of `ADR`

#### Scenario: A wrapped citation of a record in force
- **WHEN** a file holds a citation that wraps after `ADR`, and that record is in force
- **THEN** the test passes

#### Scenario: The history
- **WHEN** a file under `openspec/changes/archive/`, `CHANGELOG.md` or `docs/adr/` cites a superseded record
- **THEN** the test passes

#### Scenario: A citation of a record in force
- **WHEN** a file cites `ADR 0047`
- **THEN** the test passes

#### Scenario: Widened roots and `.conf` files are scanned
- **WHEN** `tests/invariants/test_adr_superseded_citations.py` collects scanned paths
- **THEN** each root of the scan gives at least one file, and a per-`(path, record)` history exception hides the record that it names and no other

#### Scenario: A living spec is scanned
- **WHEN** `tests/invariants/test_adr_superseded_citations.py` collects scanned paths
- **THEN** it includes the files below `openspec/specs/`

#### Scenario: A superseded citation in a living spec
- **WHEN** a file under `openspec/specs/` cites `ADR 0019`, which is superseded, and the exception list holds no key for that file and that record
- **THEN** the test fails and names the file and the line

#### Scenario: A history exception of a living spec
- **WHEN** a file under `openspec/specs/` cites a superseded record as a scenario input or as a past event, and the exception list names that file, that record and a reason
- **THEN** the test passes

## REMOVED Requirements

### Requirement: Guard moved or deleted paths named by accepted ADRs
**Reason**: One part states that `docs/adr/README.md` names the hook at one rule. No program reads that sentence, and the hook itself tells the author what to write.
**Migration**: The requirement "The path history hook guards the paths that accepted ADRs name" holds the behavior that stays.
