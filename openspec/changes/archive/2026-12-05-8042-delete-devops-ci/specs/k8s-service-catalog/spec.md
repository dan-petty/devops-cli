## MODIFIED Requirements

### Requirement: CLI reference regenerated
`docs/CLI_REFERENCE.md` and the command page SHALL list `devops k8s catalog`.

#### Scenario: Docs generation
- **WHEN** `uv run devops docs generate` runs and then `uv run pre-commit run docs-check --hook-stage manual --all-files` runs
- **THEN** the docs check passes and the command page lists `devops k8s catalog`

### Requirement: Generated command page names both SLO roots
The `devops k8s catalog` help text and generated CLI documentation SHALL state both `devops/monitoring/slos` and `k8s/devops/monitoring/slos`.

#### Scenario: Docs generation after help text update
- **WHEN** `uv run devops docs generate` runs after updating `HELP.k8s.catalog`
- **THEN** `uv run pre-commit run docs-check --hook-stage manual --all-files` exits 0
