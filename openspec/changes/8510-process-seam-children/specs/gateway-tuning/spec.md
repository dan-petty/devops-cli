## ADDED Requirements

### Requirement: The tuning starts kubectl through the process seam

`devops ai gateway tune` SHALL start each kubectl call with `run_subprocess`, SHALL retry a call that never reached the API server with tenacity, and SHALL raise `GatewayTuneError` when kubectl is not installed, so that no caller reads exit code 127 of a missing program as an empty pod list. A `kubectl exec` that ends with exit code 127 of the command in the pod SHALL reach the caller as a failed command.

#### Scenario: Missing kubectl

- **WHEN** the seam answers a kubectl call with exit code 127 and the message that the executable is not found
- **THEN** `backend_pods` raises `GatewayTuneError`

#### Scenario: Unreachable API server

- **WHEN** the first kubectl call fails with `Unable to connect to the server` and the second succeeds
- **THEN** the call returns the second answer after one wait on `clock.sleep`

### Requirement: The syntax checkers of the template sweep start through the process seam

The checkers of the template sweep SHALL start their programs with `run_subprocess`, with the content as text input and `local_read=True`, and SHALL NOT encode or decode the content.

#### Scenario: Text input

- **WHEN** a test runs a checker through the process fake
- **THEN** the fake records the content as a text input and a read-only call
