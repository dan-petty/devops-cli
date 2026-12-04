## REMOVED Requirements

### Requirement: vault-request-plans
**Reason**: Replaced by route-aligned `vault` dry-run command paths (`vault health`, `vault read`, `vault write`, `vault token revoke-self`, and `vault leases revoke`).
**Migration**: Invoke `devops vault health`, `devops vault read`, `devops vault write`, `devops vault token revoke-self`, and `devops vault leases revoke` with `--dry-run`.

### Requirement: vault-no-external-request
**Reason**: Replaced `vault audit` with `vault audit-log` so no local audit command collides with HashiCorp Vault `sys/audit`.
**Migration**: Invoke `devops --dry-run vault audit-log`.

## ADDED Requirements

### Requirement: vault-api-route-request-plans
Seven commands in `vault` SHALL carry the `request-plan` dry-run class:
`vault health`, `vault leases revoke`, `vault login`, `vault read`, `vault sync`, `vault token revoke-self`, and `vault write`.
Under dry run, each command makes zero HTTP or network requests and outputs its planned requests.

#### Scenario: Dry run on vault health
- **WHEN** user executes `devops vault health --dry-run`
- **THEN** no external request is made and the planned Vault cluster health query is printed

#### Scenario: Dry run on vault read
- **WHEN** user executes `devops vault read secret/data/app --dry-run`
- **THEN** no external request is made and the planned Vault secret read is printed

#### Scenario: Dry run on vault write
- **WHEN** user executes `devops vault write secret/data/app KEY=VAL --dry-run`
- **THEN** no external request is made and the planned Vault secret write with key names only is printed

#### Scenario: Dry run on vault sync
- **WHEN** user executes `devops vault sync secret/data/app --dry-run`
- **THEN** no external request is made and the planned Vault secret sync is printed

#### Scenario: Dry run on vault login
- **WHEN** user executes `devops vault login --method approle --role-id r --secret-id s --dry-run`
- **THEN** no external request is made and the planned Vault AppRole login with masked secret-id is printed

#### Scenario: Dry run on vault token revoke-self
- **WHEN** user executes `devops vault token revoke-self --dry-run`
- **THEN** no external request is made and the planned self-token revocation request is printed

#### Scenario: Dry run on vault leases revoke
- **WHEN** user executes `devops vault leases revoke lease-1 --dry-run`
- **THEN** no external request is made and the planned lease revocation request is printed

### Requirement: vault-audit-log-no-external-request
The `vault audit-log` command SHALL carry the `no-external-request` dry-run class. Under dry run, the command executes normally and inspects in-process audit records.

#### Scenario: Dry run on vault audit-log
- **WHEN** user executes `devops --dry-run vault audit-log`
- **THEN** the command prints in-process token audit entries normally without external requests
