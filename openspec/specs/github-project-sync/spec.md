# github-project-sync Specification

## Purpose
Enforce fail-closed behavior across GitHub Projects v2 board lookups, field provisioning, and repository linking.

## Requirements

### Requirement: Board lookup fail closed
The system SHALL raise a classified error or unread error when a board lookup command fails or returns malformed data.

#### Scenario: Lookup encounters server error
- **WHEN** GitHub returns an HTTP 500 error during project board lookup
- **THEN** system raises GitHubUnreadError and halts execution

#### Scenario: Lookup encounters malformed payload
- **WHEN** GitHub returns empty output or non-JSON data during board lookup
- **THEN** system raises GitHubUnreadError and halts execution

### Requirement: Field provisioning fail closed
The system SHALL read existing board fields through fail-closed field listing models and fail closed on field creation errors.

#### Scenario: Field listing fails
- **WHEN** field listing command exits non-zero or returns invalid payload
- **THEN** system raises an error and provisions no fields

#### Scenario: Field creation lacks scope
- **WHEN** field creation command fails with missing project scope
- **THEN** system raises GitHubScopeError naming the missing scope

### Requirement: Repository link fail closed
The system SHALL report repository linking errors and raise on non-zero command exits.

#### Scenario: Project link lacks scope
- **WHEN** linking a project board to a repository fails with a missing scope
- **THEN** system raises GitHubScopeError naming the missing scope

#### Scenario: Project link fails with non-zero exit
- **WHEN** linking a project board fails with an unclassified non-zero exit
- **THEN** system raises GitHubOperationError and reports the failure

### Requirement: Project listing fail closed
The system SHALL raise errors on failed project listings instead of returning empty results.

#### Scenario: Project listing command fails
- **WHEN** project listing command exits non-zero
- **THEN** system raises a classified or unread error instead of reporting zero boards

### Requirement: Restrict user owner cache
The system SHALL cache `@me` only when the owner argument matches the authenticated GitHub user.

#### Scenario: Organization lookup failure does not cache user
- **WHEN** an organization project lookup fails and fallback succeeds
- **THEN** system does not associate the organization name with `@me` in owner cache

### Requirement: Project template and views commands are removed
The repository MUST NOT track `.github/project-template.json`, MUST NOT register the removed `views` subgroup under `gh` or the `status`, `audit`, or `template` subcommands under `gh project`, MUST NOT expose the five removed MCP tools or two MCP resources, and `devops gh project workflows list` MUST require `--project-number`.

#### Scenario: Missing project number stops workflows list
- **WHEN** `uv run devops gh project workflows list` runs without `--project-number`
- **THEN** the command exits 1 and its message names `--project-number`
