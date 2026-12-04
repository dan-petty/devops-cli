## REMOVED Requirements

### Requirement: Vault lease revocation requires explicit lease identifier
**Reason**: Converted `devops vault leases --revoke <lease-id>` into the route-aligned subcommand `devops vault leases revoke <lease-id>` and removed `--revoke`.
**Migration**: Invoke `devops vault leases revoke <lease-id>`.

## ADDED Requirements

### Requirement: Vault lease revocation subcommand requires explicit lease identifier
The system SHALL require an explicit `<lease-id>` argument when running `devops vault leases revoke`, rejecting invocations without a lease identifier or using the removed `--revoke` flag.

#### Scenario: Missing lease identifier rejects execution
- **WHEN** user executes `devops vault leases revoke` without `<lease-id>`
- **THEN** the command exits with code 2 and reports missing argument

#### Scenario: Revoke single lease
- **WHEN** user executes `devops vault leases revoke <lease-id>` with a valid token
- **THEN** the system issues a POST request to Vault `sys/leases/revoke` and reports successful revocation
