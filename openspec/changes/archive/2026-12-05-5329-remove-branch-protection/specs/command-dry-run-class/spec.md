## REMOVED Requirements

### Requirement: gh-api-status-branch-protection-secrets-request-plans
**Reason**: The classic `devops gh branch-protection` group (`audit` and `sync`) was removed without a compatibility shim (#5329).
**Migration**: The seven remaining external-request commands are covered by `gh-api-status-secrets-request-plans`.

## ADDED Requirements

### Requirement: gh-api-status-secrets-request-plans
The seven external-request commands in `gh api`, `gh metrics`, `gh rate-limit`, `gh secret list`, `gh secret sync`, `gh status`, and `status` SHALL carry the `request-plan` dry-run class. Each command SHALL expose `--dry-run`, make zero external requests during a dry run, and output its planned requests.

#### Scenario: Dry run on gh api
- **WHEN** user executes `devops gh api repos/:owner/:repo/issues --dry-run`
- **THEN** no external request is made and the planned api request is printed

#### Scenario: Dry run on gh rate-limit
- **WHEN** user executes `devops gh rate-limit --dry-run`
- **THEN** no external request is made and the planned rate_limit request is printed

#### Scenario: Dry run on gh secrets sync
- **WHEN** user executes `devops gh secret sync -n TOKEN --dry-run`
- **THEN** no external request is made, OS Keyring and Vault are not accessed, and planned secret upload requests are printed

#### Scenario: Dry run on status
- **WHEN** user executes `devops status --dry-run`
- **THEN** no external HTTP request is made and planned statuspage requests are printed
