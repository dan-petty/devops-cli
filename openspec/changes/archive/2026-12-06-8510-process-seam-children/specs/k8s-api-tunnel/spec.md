## ADDED Requirements

### Requirement: A stop of a recorded forward checks the start time

`devops k8s tunnel stop` and `devops k8s port-forward-stop` SHALL pass the recorded `start_ticks` to `terminate_process_group`, and SHALL send no signal when the start time does not agree. `PortForwardInfo.is_alive` and `TunnelRecord.is_alive` SHALL call `process_is_running` of the process seam and MUST NOT read /proc.

#### Scenario: Reused pid

- **WHEN** a record holds a pid whose process now has another start time
- **THEN** the record is not alive and the stop sends no signal

### Requirement: The state-file lock fails on a nested take

`state_file_lock` SHALL use `filelock.FileLock` on the `.lock` file beside the state file, with mode 0o600. A thread that takes the lock a second time while it holds it SHALL get a `RuntimeError` at once.

#### Scenario: Nested take

- **WHEN** a worker thread takes the lock of one state file twice
- **THEN** the second take raises `RuntimeError` and the worker ends
