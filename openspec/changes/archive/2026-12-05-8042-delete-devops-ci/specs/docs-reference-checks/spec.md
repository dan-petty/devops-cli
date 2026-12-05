## MODIFIED Requirements

### Requirement: The docs row runs the check
The hook `docs-check` SHALL run the check, so a delivered issue that a document names as open fails the row.

#### Scenario: Docs row run
- **WHEN** `uv run pre-commit run docs-check --hook-stage manual --all-files` runs on a branch that adds the change folder of issue 2162 and `docs/TESTING.md` holds the line `Not yet (#2162)`
- **THEN** the command exits non-zero and prints `docs/TESTING.md` with the line number 1
