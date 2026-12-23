# process-seam Specification

## Purpose

Defines the process seam contracts across `devops_cli.core.process`, its callers, and its test doubles: child process creation, start-time identity, race-closed process-group signaling, reentrancy-safe state file locking, and ast-grep enforcement against bypasses.

## Requirements

### Requirement: Signal refusal
The process seam MUST refuse pid 0, pid 1, the caller pid, and the caller process group before it sends any signal.

#### Scenario: Refused signal target
- **WHEN** a test calls `DefaultProcessRunner.terminate_process_group` with pid 1, `os.getpid()`, or `os.getpgrp()`
- **THEN** the call returns False and sends no signal

### Requirement: Non-leader signal
The process seam MUST send a signal to a non-leader pid with `os.kill` and MUST NOT signal the leader of that pid's process group.

#### Scenario: Non-leader in a foreign group
- **WHEN** a contract test starts a grandchild in its own session and calls `terminate_process_group` on the grandchild
- **THEN** only the grandchild receives the signal and its leader stays alive

### Requirement: Stale start time
A stop of a recorded forward or tunnel MUST send no signal when the recorded `start_ticks` does not agree with the live process start time.

#### Scenario: Mismatched start ticks
- **WHEN** `stop_forwards` or `stop_tunnel` reads a record whose `start_ticks` do not match the live process
- **THEN** the call sends no signal and the process keeps running

### Requirement: Start time and liveness seam
The `ProcessRunner` seam MUST provide `process_start_ticks` and `process_is_running` for recorded forwards and tunnels.

#### Scenario: Fake child identity
- **WHEN** `ProcessFake` hands out a running child and a test calls `process_start_ticks` and `process_is_running`
- **THEN** the calls return fake ticks while `poll()` is None and return None and False after the child ends

### Requirement: Nested state lock
`state_file_lock` MUST use `filelock.FileLock` with mode `0o600` and MUST raise `RuntimeError` at once when one thread takes the same lock twice.

#### Scenario: Nested take
- **WHEN** a worker thread takes `state_file_lock` twice on the same state file
- **THEN** the second take raises `RuntimeError` and the worker stores it

### Requirement: Gateway kubectl seam
`gateway_tune` MUST start `kubectl` through `run_subprocess` and MUST keep exit 127 as a failure rather than returning an empty pod list.

#### Scenario: Missing kubectl
- **WHEN** `run_subprocess` returns exit code 127 for `kubectl` in `backend_pods` or `tune --estimate`
- **THEN** the command raises its typed error or fails loudly without returning an empty pod list

### Requirement: Template sweep text input
`template_sweep` MUST call `run_subprocess` with `str` input and MUST NOT encode or decode checker content.

#### Scenario: Text checker input
- **WHEN** a test runs `_run_cmd_checker` through `process_fake`
- **THEN** `run_subprocess` receives `str` input and no encode or decode call runs

### Requirement: Detached bootstrap
Devcontainer bootstrap MUST start through `spawn_detached` with `cwd`, log-file `stdout`, and `isolate_env=False`.

#### Scenario: Bootstrap spawn
- **WHEN** a test runs the detached devcontainer bootstrap
- **THEN** `process_fake` records `spawn_detached` with `cwd`, log-file `stdout`, and `isolate_env=False`

### Requirement: Service probe forward stop
`service_probe` MUST start its forward in the caller process group and MUST stop it with `terminate`, `wait(timeout)`, and `kill`.

#### Scenario: Forward with-block exit
- **WHEN** the forward with-block exits in a test
- **THEN** `RunningForward` records `terminate`, `wait`, and `kill` as appropriate on exit

### Requirement: Process-seam rule
The repository MUST include the ast-grep rule `process-seam-subprocess` and its rule test so that any new `subprocess`, `os.system`, or `asyncio` subprocess call in `src/` outside `core/process.py` fails the scan.

#### Scenario: Rule test and scan
- **WHEN** a check runs `ast-grep test --skip-snapshot-tests` and `ast-grep scan --error=unused-suppression --error=no-suppress-all`
- **THEN** the rule test passes and the scan reports zero hits

### Requirement: Killpg rule update
The `process-killpg-guarded` rule MUST drop `_terminate_process_group_os` and `_terminate_process_group_async` from its regex and note and MUST keep its rule test passing.

#### Scenario: Updated killpg rule
- **WHEN** a check runs `ast-grep test --skip-snapshot-tests`
- **THEN** the `process-killpg-guarded` rule test passes without the removed helper names

### Requirement: GH token retry
The gh token lookup MUST use `tenacity` with two attempts, `subprocess.TimeoutExpired` as the retry type, and `clock.sleep` as the wait.

#### Scenario: Token timeout retry
- **WHEN** a test makes `gh auth token` time out once and succeed on the second call
- **THEN** the lookup makes two calls and records one `clock.sleep(0.0)`

### Requirement: A cancellation probe stops the child
`ProcessRunner` SHALL accept a keyword-only cancellation probe for a run. While the child runs, it SHALL poll the probe. When the probe raises, it SHALL stop the child process tree and re-raise the probe's error.

#### Scenario: A probe raises during a child run
- **WHEN** `uv run pytest -q tests/core/test_process_contract.py -k cancel_probe` runs a real child that sleeps and a probe that raises after two polls
- **THEN** the child process tree ends and the runner raises the probe's error.

### Requirement: SigintHold preserves SIG_IGN for parent and child processes
When the current `SIGINT` disposition is `signal.SIG_IGN`, `SigintHold.start()` SHALL leave `signal.SIG_IGN` installed rather than installing a Python handler, so child processes started via `run_subprocess` inherit `SIG_IGN` across `exec()`.

#### Scenario: Child inherits SIG_IGN while parent ignores SIGINT
- **WHEN** a process with `SIGINT` set to `SIG_IGN` enters `SigintHold.start()` and starts a child via `run_subprocess`
- **THEN** the child observes `signal.getsignal(signal.SIGINT) == signal.SIG_IGN` and the parent keeps `SIG_IGN` after `release()`

### Requirement: A missing working directory
`run_subprocess` SHALL name the working directory, and not the program, in the `stderr` of a child that cannot start because its `cwd` does not exist. The return code SHALL be 127.

#### Scenario: Git in a missing folder
- **WHEN** `run_subprocess` runs `git tag` with a `cwd` that does not exist
- **THEN** the return code is 127, and `stderr` is `Working directory '<cwd>' not found`
