## ADDED Requirements

### Requirement: The tuning starts kubectl through the process seam

`devops ai gateway tune` SHALL start each kubectl call with `run_subprocess`. It SHALL retry a call that never reached the API server with tenacity. It SHALL raise `GatewayTuneError` when kubectl is not installed, so no caller reads exit code 127 of a missing program as an empty pod list. A `kubectl exec` that ends with exit code 127 of the command in the pod SHALL reach the caller as a failed command.

#### Scenario: Missing kubectl

- **WHEN** the seam answers a kubectl call with exit code 127 and the message that the executable is not found
- **THEN** `backend_pods` raises `GatewayTuneError`

#### Scenario: Unreachable API server

- **WHEN** the first kubectl call fails with `Unable to connect to the server` and the second succeeds
- **THEN** the call returns the second answer after one wait on `clock.sleep`
