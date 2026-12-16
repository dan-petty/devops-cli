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
- **THEN** it includes `k8s/devops`, `docs` (outside `docs/adr`), `.agents/skills`, `k8s/README.md`, root `*.md`, and `.conf` files, and respects per-`(path, record)` history exceptions

#### Scenario: A living spec is scanned
- **WHEN** `tests/invariants/test_adr_superseded_citations.py` collects scanned paths
- **THEN** it includes `openspec/specs/decision-steps/spec.md`

#### Scenario: A superseded citation in a living spec
- **WHEN** a file under `openspec/specs/` cites `ADR 0019`, which is superseded, and the exception list holds no key for that file and that record
- **THEN** the test fails and names the file and the line

#### Scenario: A history exception of a living spec
- **WHEN** a file under `openspec/specs/` cites a superseded record as a scenario input or as a past event, and the exception list names that file, that record and a reason
- **THEN** the test passes. The exception holds no line number, and the test fails when the exception names a file that does not exist, a record that the file does not cite, or an empty reason
