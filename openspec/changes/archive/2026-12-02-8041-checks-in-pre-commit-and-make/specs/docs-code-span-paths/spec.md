## MODIFIED Requirements

### Requirement: Glob matches a tracked file or directory
The rule SHALL report a finding when a code span holds a glob that matches no tracked file and no tracked directory, and SHALL match trailing-slash directory globs against ancestor directories of tracked files.

#### Scenario: Directory glob passes and missing glob fails
- **WHEN** a document holds `tests/docs/*_cases/` and `src/devops_cli/docs/*.missing` where git tracks `tests/docs/one_cases/a.py`
- **THEN** `tests/docs/*_cases/` passes and `src/devops_cli/docs/*.missing` reports one finding
