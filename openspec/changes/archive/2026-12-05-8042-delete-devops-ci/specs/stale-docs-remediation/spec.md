## MODIFIED Requirements

### Requirement: Documentation gates pass after remediation
`uv run devops docs check` and `uv run pre-commit run docs-check --hook-stage manual --all-files` SHALL pass after all edits and doc regeneration.

#### Scenario: Running documentation validation gates
- **WHEN** `uv run devops docs check && uv run pre-commit run docs-check --hook-stage manual --all-files` runs
- **THEN** both commands exit 0
