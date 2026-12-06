## ADDED Requirements

### Requirement: A signal to a process group refuses the pids of the caller

`terminate_process_group` of the process seam SHALL return False and send no signal for a pid of 1 or below, the pid of the caller and the process group of the caller. `ProcessFake.terminate_process_group` SHALL apply the same refusals first.

#### Scenario: Refused target

- **WHEN** a test calls `terminate_process_group` with signal 0 and the pid 0, 1, -1, `os.getpid()` and `os.getpgrp()`
- **THEN** each call returns False on the real runner and on the fake

### Requirement: A signal reaches the leader of a group only for a leader

`terminate_process_group` SHALL call `os.killpg` for a pid that leads its process group and `os.kill` for each other pid, so the leader of a foreign group never gets the signal for a non-leader. A pid that does not exist, and a pid that the caller may not signal, SHALL give False.

#### Scenario: Non-leader in a foreign group

- **WHEN** a contract test starts a detached leader with a grandchild in its group and calls `terminate_process_group` on the grandchild
- **THEN** the grandchild ends and the leader still runs

#### Scenario: Leader

- **WHEN** a contract test calls `terminate_process_group` on a detached leader
- **THEN** the leader ends

### Requirement: A signal with a start time reaches only the process that started then

`terminate_process_group` SHALL take an optional `start_ticks`. With it, the runner SHALL open a pidfd, compare the start time of the pid with `start_ticks`, and send the signal through that pidfd only when they agree. It SHALL send no signal when they differ.

#### Scenario: Start time that does not agree

- **WHEN** a test calls `terminate_process_group` with signal 0 for a running child and a start time that is one tick off
- **THEN** the call returns False, and with the real start time it returns True

### Requirement: The seam reads the start time and the liveness of a pid

`ProcessRunner` SHALL provide `process_start_ticks(pid)` and `process_is_running(pid, start_ticks)`. `DefaultProcessRunner` SHALL read /proc/<pid>/stat, and where /proc cannot be read it SHALL test the pid with signal 0. `ProcessFake` SHALL answer both for the children that it handed out, with fake ticks while `poll()` gives None, and None and False for each other pid, and it MUST NOT read /proc or signal a real process.

#### Scenario: Running child and ended child

- **WHEN** a test starts a child, reads its start time and then ends and reaps it
- **THEN** the liveness is True for the start time while it runs, and the start time is None and the liveness False after it ends

### Requirement: A detached child takes a working directory and a log file

`spawn_detached` SHALL accept `cwd` and `log`. The child SHALL run in `cwd` and write its output to the open file `log`, or to nowhere when there is none.

#### Scenario: Bootstrap spawn

- **WHEN** a test runs the post-start step of the devcontainer with the autostart on
- **THEN** the fake records one detached call in the workspace, with a log file and `isolate_env=False`

### Requirement: The gh token lookup retries a timeout with tenacity

The lookup of `gh auth token` SHALL retry on `subprocess.TimeoutExpired` with tenacity, in at most `DEFAULT_GH_AUTH_TOKEN_ATTEMPTS` attempts, and SHALL read the wait from `clock.sleep`. It SHALL keep returning the token and the reason.

#### Scenario: One timeout

- **WHEN** a test makes `gh auth token` time out once and answer on the second call
- **THEN** the lookup makes two calls and returns the token

### Requirement: A child starts only through the process seam

No module of `src/` outside `src/devops_cli/core/process.py` SHALL start a child with `subprocess`, `os` or `asyncio`. The ast-grep rule `process-seam-subprocess` SHALL fail the scan for a call of `subprocess.run`, `subprocess.Popen`, `subprocess.call`, `subprocess.check_call` or `subprocess.check_output`, of an `os` function that starts a program, of `asyncio.create_subprocess_exec` or `asyncio.create_subprocess_shell`, and for a `from subprocess import` of one of the five names.

#### Scenario: Rule test and scan

- **WHEN** a test runs `ast-grep test --skip-snapshot-tests` and `ast-grep scan`
- **THEN** the rule test passes and the scan reports no hit
