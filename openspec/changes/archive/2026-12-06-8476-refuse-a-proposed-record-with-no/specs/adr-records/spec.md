# adr-records Delta Specification

## ADDED Requirements

### Requirement: A proposed record names the active change of its issue
The check of `docs/adr/` SHALL report a record with `status: proposed` when its front matter names no `issue`, or when that issue has no active change folder. A record of another status SHALL pass this rule. `record_problems` SHALL require the keyword `active_issues` and SHALL send no request.

#### Scenario: A proposed record with no active change
- **WHEN** `record_problems` reads a record with `status: proposed` and `issue: 4`, and `active_issues=frozenset()`
- **THEN** it returns one problem that names the file and issue 4

#### Scenario: A proposed record with its active change
- **WHEN** `record_problems` reads the same record with `active_issues=frozenset({4})`
- **THEN** it returns no problem for the active-change rule

#### Scenario: A proposed record with no issue
- **WHEN** `record_problems` reads a record with `status: proposed` and no `issue`, and `active_issues=frozenset()`
- **THEN** it returns one problem that names the file and the missing issue

#### Scenario: Two proposed records with different issues
- **WHEN** `record_problems` reads a record with `issue: 4` and a record with `issue: 5`, and `active_issues=frozenset({4})`
- **THEN** it returns a problem for the record with issue 5 only

#### Scenario: An accepted record needs no active change
- **WHEN** `record_problems` reads a record with `status: accepted` and `issue: 5`, and `active_issues=frozenset()`
- **THEN** it returns no problem for the active-change rule

#### Scenario: The active change folders of a checkout
- **WHEN** `active_change_issues(root)` runs on a root that holds the folders `openspec/changes/12-a/` and `openspec/changes/archive/2026-01-01-13-b/` and the file `openspec/changes/14-c.md`
- **THEN** it reads each folder whose name fullmatches `CONST_OPENSPEC_CHANGE_NAME_RE`, and returns `frozenset({12})`

#### Scenario: A caller omits the active issues
- **WHEN** a caller runs `record_problems(texts)` with no `active_issues`
- **THEN** the call raises `TypeError`

#### Scenario: The records of the repository
- **WHEN** `uv run pytest -n 0 tests/invariants/test_adr_records.py` runs
- **THEN** the test passes `active_issues=active_change_issues(REPO_ROOT)`, and every record with `status: proposed` names an issue with an active change folder

## MODIFIED Requirements

### Requirement: Code, tests and workflows cite the record in force
A test SHALL read the status from the front matter of each `docs/adr/*.md` and SHALL fail on an `ADR <number>` citation in `src/`, `tests/` or `.github/` whose record is superseded, also when `ADR` ends a line and the number starts the next one. It SHALL name the line where the match starts. Archived change folders, `CHANGELOG.md` and `docs/adr/` SHALL stay out of the scan.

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
- **WHEN** a file cites `ADR 0021`
- **THEN** the test passes
