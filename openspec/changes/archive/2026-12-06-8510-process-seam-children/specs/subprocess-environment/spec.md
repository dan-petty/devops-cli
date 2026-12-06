## ADDED Requirements

### Requirement: A signal to a process group refuses the pids of the caller

`terminate_process_group` of the process seam SHALL return False and send no signal for a pid of 1 or below. It SHALL do the same for the pid of the caller and the process group of the caller. `ProcessFake.terminate_process_group` SHALL apply the same refusals first.

#### Scenario: Refused target

- **WHEN** a test calls `terminate_process_group` with signal 0 and the pid 0, 1, -1, `os.getpid()` and `os.getpgrp()`
- **THEN** each call returns False on the real runner and on the fake

### Requirement: A signal reaches the leader of a group only for a leader

`terminate_process_group` SHALL call `os.killpg` for a pid that leads its process group. It SHALL call `os.kill` for each other pid, so the leader of a foreign group never gets the signal for a non-leader. A pid that does not exist, and a pid that the caller may not signal, SHALL give False.

#### Scenario: Non-leader in a foreign group

- **WHEN** a contract test starts a detached leader with a grandchild in its group and calls `terminate_process_group` on the grandchild
- **THEN** the grandchild ends and the leader still runs

#### Scenario: Leader

- **WHEN** a contract test calls `terminate_process_group` on a detached leader
- **THEN** the leader ends

### Requirement: A signal with a start time reaches only the process that started then

`terminate_process_group` SHALL take an optional `start_ticks`. With it, the runner SHALL open a pidfd and compare the start time of the pid with `start_ticks`. It SHALL send the signal through that pidfd only when they agree. It SHALL send no signal when they differ.

#### Scenario: Start time that does not agree

- **WHEN** a test calls `terminate_process_group` with signal 0 for a running child and a start time that is one tick off
- **THEN** the call returns False, and with the real start time it returns True

#### Scenario: Non-leader with a start time

- **WHEN** a test stops a grandchild that is no group leader with a matching start time and with another one
- **THEN** only the matching call signals the grandchild

### Requirement: A signal with a start time still works where the pidfd does not

Where `os.pidfd_open` does not exist, the runner SHALL check the start time and then send the signal. It SHALL do the same when `os.pidfd_open` fails with an error other than a missing process. When the kernel answers EINVAL for the group flag, the runner SHALL read the start time again just before `os.killpg`. A time that changed sends nothing.

#### Scenario: Refused pidfd

- **WHEN** a test makes `os.pidfd_open` raise `PermissionError` and stops a real child with its start time
- **THEN** the child ends, and a start time that is one tick off sends no signal

#### Scenario: Missing pidfd

- **WHEN** a test removes `os.pidfd_open` and stops a real child with its start time
- **THEN** the child ends, and a start time that is one tick off sends no signal

#### Scenario: Group flag refused with EINVAL

- **WHEN** a test makes `signal.pidfd_send_signal` raise EINVAL and the start time changes between the two reads
- **THEN** the call returns False and the leader still runs

### Requirement: The seam reads the start time and the liveness of a pid

`ProcessRunner` SHALL provide `process_start_ticks(pid)` and `process_is_running(pid, start_ticks)`. `DefaultProcessRunner` SHALL read /proc/<pid>/stat. Where /proc cannot be read, it SHALL test the pid with signal 0. It SHALL return False for a pid of 1 or below.

`ProcessFake` SHALL answer both methods for the children that it handed out. It SHALL give fake ticks while `poll()` gives None. It SHALL give None and False for each other pid. It MUST NOT read /proc or signal a real process.

#### Scenario: Running child and ended child

- **WHEN** a test starts a child, reads its start time and then ends and reaps it
- **THEN** the liveness is True for the start time while it runs
- **AND** the start time is None and the liveness is False after it ends

#### Scenario: No /proc and a pid of 1 or below

- **WHEN** a test points the /proc root at a missing directory and asks for the liveness of pid 0, 1 and -1
- **THEN** each answer is False

### Requirement: A detached child takes a working directory and a log file

`spawn_detached` SHALL accept `cwd` and `log`. The child SHALL run in `cwd`. It SHALL write its output to the open file `log`, or to nowhere when there is none.

#### Scenario: Bootstrap spawn

- **WHEN** a test runs the post-start step of the devcontainer with the autostart on
- **THEN** the fake records one detached call in the workspace, with a log file and `isolate_env=False`

### Requirement: The syntax checkers of the template sweep start through the process seam

The checkers of the template sweep SHALL start their programs with `run_subprocess`. They SHALL pass the content as text input and set `local_read=True`. They SHALL NOT encode or decode the content.

#### Scenario: Text input

- **WHEN** a test runs a checker through the process fake
- **THEN** the fake records the content as a text input and a read-only call

### Requirement: A child starts only through the process seam

No module of `src/` outside `src/devops_cli/core/process.py` SHALL start a child with `subprocess`, `os` or `asyncio`. The ast-grep rule `process-seam-subprocess` SHALL fail the scan for each such call. It SHALL also fail a `from subprocess import` of `run`, `Popen`, `call`, `check_call` or `check_output`.

#### Scenario: Rule test and scan

- **WHEN** a test runs `ast-grep test --skip-snapshot-tests` and `ast-grep scan`
- **THEN** the rule test passes and the scan reports no hit
