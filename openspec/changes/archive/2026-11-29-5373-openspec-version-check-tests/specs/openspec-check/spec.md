## ADDED Requirements

### Requirement: Gate unreadable version detail
The OpenSpec gate MUST report the full `MESSAGES.openspec.version_unreadable` detail when `openspec --version` exits nonzero.

#### Scenario: Nonzero version exit in the gate
- **WHEN** a gate test runs `check_openspec` and the fake `openspec --version` exits 1
- **THEN** the `GateCheck.VERSION` finding detail equals the formatted `MESSAGES.openspec.version_unreadable` text

### Requirement: Gate reads nonzero exit as no version
`version_finding` MUST treat a nonzero exit of `openspec --version` as no version even when stdout holds version text.

#### Scenario: Gate nonzero exit with version output
- **WHEN** the `openspec --version` run exits 1 and prints `1.17.0` or an older version to stdout
- **THEN** `version_finding` reports the unreadable version finding instead of passing or reporting `version_differs`

### Requirement: Hand-edited skill proves early return
The version-mismatch gate test MUST hand-edit a committed `SKILL.md` so the missing `regenerate` check proves early return.

#### Scenario: Hand-edited committed skill
- **WHEN** a gate test hand-edits a committed `SKILL.md` with an older `openspec` binary and runs `check_openspec`
- **THEN** the finding detail holds `npm ci --ignore-scripts` and does not hold `regenerate`
