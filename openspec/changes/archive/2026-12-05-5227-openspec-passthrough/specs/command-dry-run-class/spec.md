## MODIFIED Requirements

### Requirement: openspec-archive-regenerate-no-external-request
`openspec archive`, `openspec update`, and the read pass-through commands (`validate`, `list`, `show`, `status`, `instructions`) SHALL carry the `no-external-request` dry-run class, running locally without external requests.

#### Scenario: Dry run on openspec archive
- **WHEN** user executes `devops --dry-run openspec archive 1234-example`
- **THEN** the command lists the two OpenSpec commands that it would run and runs none

#### Scenario: Dry run on openspec update
- **WHEN** user executes `devops --dry-run openspec update`
- **THEN** the command lists the planned OpenSpec update command and runs none
