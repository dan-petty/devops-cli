## REMOVED Requirements

### Requirement: Top-level permissions on the four workflows
**Reason**: `codeql.yml` is deleted, so the requirement and its scenario name a file that does not exist.
**Migration**: The requirement "Top-level permissions on the three workflows" holds the rule for the files that stay.

## ADDED Requirements

### Requirement: Top-level permissions on the three workflows
Each of `ci.yml`, `cleanup-devcontainer.yml` and `copilot-setup-steps.yml` MUST declare `permissions: {}` at the top level, so a new job gets no token scope.

#### Scenario: No default write scope in the three workflows
- **WHEN** `uv run devops ci --check --only actionlint,zizmor` runs on the change
- **THEN** the command exits 0 and reports no `actionlint` or `zizmor` finding on the three files

### Requirement: Published Scorecard results
The Scorecard workflow SHALL publish its results to the Scorecard API, and a publication that the API refuses MUST fail the run. A refused publication MUST NOT stop the upload of the SARIF result to code scanning. The workflow MUST set no `env` and no `defaults` at the top level or on the scan job.

#### Scenario: The API accepts the publication
- **WHEN** a person or an agent starts `scorecard.yml` by hand on `main`
- **THEN** the run ends green, and its log shows `Publication enabled: true` and holds no `Unable to POST scorecard results to webapp`
