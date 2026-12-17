## ADDED Requirements

### Requirement: A private TMPDIR is removed after its processes end
Before `run_subprocess` or the stop of the recorded children removes a private `TMPDIR`, it SHALL
send SIGKILL to each process that has that folder as its `TMPDIR` and that the user can read. It
SHALL send no signal to another process.

#### Scenario: A child leaves a process that writes
- **WHEN** a child with `private_tmpdir=True` ends and leaves a process that writes to its `TMPDIR`
- **THEN** the process stops, no folder stays and the call gives the exit code of the child
