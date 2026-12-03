## ADDED Requirements

### Requirement: Heartbeat ping URL is a managed credential
The managed credentials SHALL declare `healthchecks.ping_url` as an optional keyring credential with keyring entry `healthchecks_ping_url`. The row that pushes it to the cluster is data of the environment tree, and no such row SHALL be in `src/`.

#### Scenario: The credential table holds the heartbeat key
- **WHEN** the managed credentials are inspected
- **THEN** `healthchecks.ping_url` is declared with keyring entry `healthchecks_ping_url`
