# Spec Delta

## MODIFIED Requirements

### Requirement: Top-level permissions on the Scorecard-checked workflows
Each of `ci.yml` and `ghcr-retention.yml` MUST declare `permissions: {}` at the top level, so a new job gets no token scope.

#### Scenario: No default write scope on the workflows
- **WHEN** `uv run pre-commit run actionlint --hook-stage manual --all-files && uv run pre-commit run zizmor --hook-stage manual --all-files` runs on the change
- **THEN** the command exits 0 and reports no `actionlint` or `zizmor` finding on both files
