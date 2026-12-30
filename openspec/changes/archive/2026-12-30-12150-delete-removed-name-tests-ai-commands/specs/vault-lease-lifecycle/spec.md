# Spec Delta

## MODIFIED Requirements

### Requirement: Vault lease revocation subcommand requires explicit lease identifier
The system SHALL require an explicit `<lease-id>` argument when running `devops vault leases revoke`, rejecting invocations without a lease identifier.

#### Scenario: Missing lease identifier rejects execution
- **WHEN** user executes `devops vault leases revoke` without `<lease-id>`
- **THEN** the command exits with code 2 and reports missing argument

#### Scenario: Revoke single lease
- **WHEN** user executes `devops vault leases revoke <lease-id>` with a valid token
- **THEN** the system issues a POST request to Vault `sys/leases/revoke` and reports successful revocation
