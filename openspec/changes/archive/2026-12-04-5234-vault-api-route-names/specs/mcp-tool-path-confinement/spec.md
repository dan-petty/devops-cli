## MODIFIED Requirements

### Requirement: Vault secret paths
The `vault_read.path` and `vault_sync.path` parameters SHALL be recorded in `NOT_A_FILE_PATH` as Vault secret paths, not filesystem paths.

#### Scenario: Vault path exemption
- **WHEN** The audit reads `vault_read.path` or `vault_sync.path`.
- **THEN** The audit accepts the parameter only through its `NOT_A_FILE_PATH` reason and not through a filesystem confinement.
