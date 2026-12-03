## ADDED Requirements

### Requirement: Heartbeat ping URL is a managed credential
The managed credentials SHALL declare `healthchecks.ping_url` as an optional keyring credential with keyring entry `healthchecks_ping_url`. A cluster Secret row `monitoring/alertmanager-healthchecks` of stack `infra` with one optional key `url` from this credential SHALL be built by the loader from `cluster-secrets.toml` of the environment tree, and no such row SHALL be in `src/`.

#### Scenario: The credential table holds the heartbeat key
- **WHEN** the managed credentials are inspected
- **THEN** `healthchecks.ping_url` is declared with keyring entry `healthchecks_ping_url`

#### Scenario: The keyring holds no ping URL
- **WHEN** the keyring holds no value for `healthchecks_ping_url` and `devops k8s push-secrets --only monitoring/alertmanager-healthchecks` runs
- **THEN** the push skips the entry with a warning naming `devops config set healthchecks.ping_url`
