## RENAMED Requirements

- FROM: `### Requirement: A child that gets the session's token stops with its process group`
- TO: `### Requirement: Every child stops with its descendant tree`

## MODIFIED Requirements

### Requirement: Every child stops with its descendant tree
The process runner SHALL start each child that gets the session's token in a session of its own. A timeout, a Ctrl+C or another error while a sync child runs SHALL stop the child, each descendant of the child that the process table shows before the first signal, also a descendant in another session, and the process group of a child in its own session. A child that ends before its timeout SHALL get no signal.

#### Scenario: A timeout
- **WHEN** a git child starts a helper and runs past its timeout
- **THEN** the call raises `subprocess.TimeoutExpired`, and neither the child nor the helper is alive

#### Scenario: A Ctrl+C during a git commit
- **WHEN** `git commit -a` runs a `pre-commit` hook that sleeps, and the process gets SIGINT
- **THEN** the call raises `KeyboardInterrupt`, and `.git/index.lock` is gone

#### Scenario: A child with the token and a grandchild in another session
- **WHEN** a git child that gets the token starts a grandchild in a session of its own and runs past its timeout
- **THEN** the call raises `subprocess.TimeoutExpired`, and neither the child nor the grandchild is alive

#### Scenario: A child in the group of the caller and a grandchild in another session
- **WHEN** a child with no token starts a grandchild in a session of its own and runs past its timeout
- **THEN** the call raises `subprocess.TimeoutExpired`, and neither the child nor the grandchild is alive

#### Scenario: A child that ends before its timeout
- **WHEN** a child starts a process in a session of its own with no stream of the child, and exits with code 0 before its timeout
- **THEN** the call returns exit code 0, and the process that the child started is still alive

## ADDED Requirements

### Requirement: A stop sends SIGINT after a Ctrl+C, then SIGTERM, then SIGKILL
After a Ctrl+C, the process runner SHALL send SIGINT to the process group of a child in its own session, which the terminal does not reach, and wait up to 0.25 s, as `subprocess.run` waits after a Ctrl+C. Then the child, each descendant and that group SHALL get SIGTERM, then up to `DEFAULT_SHELL_STOP_GRACE_SECONDS` to end, then SIGKILL.

#### Scenario: A Ctrl+C before the SIGTERM
- **WHEN** the process gets SIGINT while a git child that gets the token runs, and the child and its grandchild in another session ignore SIGINT and SIGTERM
- **THEN** the call raises `KeyboardInterrupt`, the child records SIGINT before SIGTERM, and neither the child nor the grandchild is alive

#### Scenario: A child and a grandchild that ignore SIGTERM
- **WHEN** a child and its grandchild ignore SIGTERM, and the child runs past its timeout
- **THEN** the child records SIGTERM, and after the grace neither the child nor the grandchild is alive

### Requirement: A sync child that times out or fails a check records its outcome
The process runner SHALL record the outcome of a sync child that times out, that a Ctrl+C or another error stops, or that ends with a non-zero exit code under `check=True`. The span of the child SHALL have an error status, a failed checked child SHALL put its masked error sample on the span, and `SUBPROCESS_DURATION` SHALL get a point with status `error`. The process runner SHALL raise `subprocess.CalledProcessError` for a failed checked child after it records the outcome.

#### Scenario: A timeout and a failed checked call
- **WHEN** one child runs past its timeout and another child ends with exit code 1 and a token in its standard error under `check=True`
- **THEN** the calls raise `subprocess.TimeoutExpired` and `subprocess.CalledProcessError`, each span has an error status, the span of the failed child holds the error sample with the token masked, and `devops_cli_subprocess_duration_seconds` has a point with status `error` for each program
