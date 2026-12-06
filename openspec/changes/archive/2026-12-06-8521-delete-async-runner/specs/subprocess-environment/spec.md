# subprocess-environment Delta Specification

## REMOVED Requirements

### Requirement: Async run refuses denied environment
`ProcessFake.run_async` SHALL call `build_subprocess_env` with the call's `env`, `isolate_env`, and `extra_allowed_env` before it returns an answer.

#### Scenario: Denied key fails an async run
- **WHEN** a test awaits `process_fake.run_async(["cmd"], env={"PYTEST_ADDOPTS": "-n 2"})`
- **THEN** `SecurityError` is raised with the message `"Prohibited dangerous environment variable override: 'PYTEST_ADDOPTS'"`

## MODIFIED Requirements

### Requirement: Environment flags reach the check
`ProcessFake.run` and `spawn_detached` SHALL pass `isolate_env` and `extra_allowed_env` to `build_subprocess_env` and record them on `ProcessCall`.

#### Scenario: Flags are forwarded
- **WHEN** a test calls each entry point with `isolate_env=False` and `extra_allowed_env={"FOO"}` and spies on `build_subprocess_env`
- **THEN** each spy call receives `isolate_env` false and `extra_allowed_keys` containing `FOO`, and each recorded call holds the same flags

### Requirement: The process seam records each child that it starts

The process seam SHALL record each child that `run`, `spawn_sandbox` and `spawn_attached` start, in one registry of the module that holds the seam, so the child of an earlier call stays found when `get_process_runner()` gives a new runner. It SHALL NOT record a child of `spawn_detached`, which is made to outlive the command. The seam SHALL drop an entry whose child has ended.

#### Scenario: A stop reaches each recorded child and no detached child

- **WHEN** a test starts a child through `run`, `spawn_sandbox` and `spawn_attached`, starts one through `spawn_detached`, and then calls `stop_children(signal.SIGTERM)` on the fake process runner
- **THEN** the fake records SIGTERM for each of the three children and records no signal for the detached child

#### Scenario: A detached child runs on

- **WHEN** a test starts a real child through `spawn_detached` and calls `stop_children(signal.SIGTERM)`
- **THEN** the child still runs, and the test stops it through its own process group

### Requirement: A child start after the stop begins is refused

`refuse_new_children()` SHALL set a stopping flag of the module that holds the seam. After it runs, `run_subprocess`, `spawn_sandbox` and `spawn_attached` SHALL raise `SubprocessError` with the new `ToolErrorMessages` text and SHALL start no child. `reset_child_stop()` SHALL clear the registry and the flag, and the hermetic floor SHALL call it after each test.

#### Scenario: A refused child start

- **WHEN** a test calls `refuse_new_children()` and then calls each of the three seam methods on the fake runner
- **THEN** each call raises `SubprocessError` with the new message, and the fake records no start

#### Scenario: A reset allows a child again

- **WHEN** a test calls `refuse_new_children()`, then `reset_child_stop()`, and then `run_subprocess`
- **THEN** the call starts a child
