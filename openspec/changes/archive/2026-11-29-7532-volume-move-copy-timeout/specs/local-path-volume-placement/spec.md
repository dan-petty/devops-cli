## ADDED Requirements

### Requirement: Step 5 copy bound from settings
`devops k8s volume move` SHALL take the timeout of the step 5 `pv-migrate` copy from `k8s.volume_move_copy_timeout_seconds`, defaulting to `DEFAULT_K8S_VOLUME_MOVE_COPY_TIMEOUT_SECONDS` (3600 s) and rejecting zero or negative values.

#### Scenario: A raised bound reaches the pv-migrate run
- **WHEN** `k8s.volume_move_copy_timeout_seconds` is set to 7200 during a volume move
- **THEN** the `pv-migrate` subprocess receives `timeout=7200.0`

#### Scenario: Default and validation bounds
- **WHEN** `k8s.volume_move_copy_timeout_seconds` is omitted or set to `0`
- **THEN** the omitted default equals 3600 s and `0` raises a validation error naming `volume_move_copy_timeout_seconds`

### Requirement: Help names the copy timeout setting
The help of `devops k8s volume move` SHALL name `k8s.volume_move_copy_timeout_seconds`.

#### Scenario: Help of the move command
- **WHEN** a test renders the help of `devops k8s volume move`
- **THEN** the help text contains `k8s.volume_move_copy_timeout_seconds`
