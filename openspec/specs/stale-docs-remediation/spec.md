# stale-docs-remediation Specification

## Purpose

Keep live documentation, knowledge base pages, and `ai.tasks.compose` environment settings consistent with the codebase while preserving historical calibration and audit records under `docs/agent/archive/`.

## Requirements

### Requirement: Compose task supports standard task environment variables
`AITasksConfig.compose` in `src/devops_cli/config/settings.py` SHALL declare `Variable(fields=_TASK_VARIABLES)` so `DEVOPS_CLI_AI_TASK_COMPOSE_*` overrides apply and appear in generated reference docs.

#### Scenario: Environment variables override ai.tasks.compose
- **WHEN** `DEVOPS_CLI_AI_TASK_COMPOSE_PROVIDER` and `DEVOPS_CLI_AI_TASK_COMPOSE_MODEL` are set in the environment
- **THEN** `load_settings().ai.tasks.compose` reflects both values

### Requirement: Single coverage rule source
`docs/TESTING.md` SHALL link to `CONTRIBUTING.md` for the 85% coverage floor and 90% changed-line rule rather than restating them.

#### Scenario: Coverage rule checked in docs/TESTING.md
- **WHEN** `docs/TESTING.md` is inspected under `### Coverage`
- **THEN** it links to `CONTRIBUTING.md` for the coverage thresholds

### Requirement: Historical records moved to archive
`docs/SELF_IMPROVEMENT.md` calibration records and historical case studies, and the completed Kubernetes and Logs tab audits from `docs/DASHBOARD_TABS_AUDIT.md`, SHALL live in `docs/agent/archive/` with links in the source documents.

#### Scenario: Source docs link to archived records
- **WHEN** `docs/SELF_IMPROVEMENT.md`, `docs/DASHBOARD_TABS_AUDIT.md`, and `docs/agent/archive/` are checked
- **THEN** the archived sections reside under `docs/agent/archive/` and the source docs link to them

### Requirement: Documentation gates pass after remediation
`uv run devops docs check` and `uv run pre-commit run docs-check --hook-stage manual --all-files` SHALL pass after all edits and doc regeneration.

#### Scenario: Running documentation validation gates
- **WHEN** `uv run devops docs check && uv run pre-commit run docs-check --hook-stage manual --all-files` runs
- **THEN** both commands exit 0
