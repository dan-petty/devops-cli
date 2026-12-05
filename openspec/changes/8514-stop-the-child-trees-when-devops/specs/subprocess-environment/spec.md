## ADDED Requirements

### Requirement: The process seam records each child that it starts

The process seam SHALL record each child that `run`, `run_async`, `spawn_sandbox` and `spawn_attached` start, in one registry of the module that holds the seam, so the child of an earlier call stays found when `get_process_runner()` gives a new runner. It SHALL NOT record a child of `spawn_detached`, which is made to outlive the command. The seam SHALL drop an entry whose child has ended.

#### Scenario: A stop reaches each recorded child and no detached child

- **WHEN** a test starts a child through `run`, `run_async`, `spawn_sandbox` and `spawn_attached`, starts one through `spawn_detached`, and then calls `stop_children(signal.SIGTERM)` on the fake process runner
- **THEN** the fake records SIGTERM for each of the four children and records no signal for the detached child

#### Scenario: A detached child runs on

- **WHEN** a test starts a real child through `spawn_detached` and calls `stop_children(signal.SIGTERM)`
- **THEN** the child still runs, and the test stops it through its own process group

### Requirement: A child stop signals the tree of each recorded child without reaping it

`stop_children(sig)` SHALL send `sig` to each recorded child that still runs, through that child's own object, and to each descendant that psutil finds, also a descendant in another session. It SHALL wait the stop grace, above the 5 s that a nested devops process takes to export, and then SHALL send SIGKILL to each survivor. It MUST NOT wait for or reap a direct child: it SHALL read the end of a direct child with `os.waitid(os.P_PID, pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)`.

#### Scenario: A survivor gets SIGKILL after the stop grace

- **WHEN** a test starts a real child that ignores SIGTERM, that child starts a grandchild in another session that ignores SIGTERM, and the test calls `stop_children(signal.SIGTERM)`
- **THEN** the child and the grandchild have ended after the stop grace, and the child recorded SIGTERM and then SIGKILL

#### Scenario: The owner of a child keeps its exit code

- **WHEN** a worker thread runs `run_subprocess` on a real child, and another thread calls `stop_children(signal.SIGTERM)`
- **THEN** the worker sees return code -15 or -9, and never 0

### Requirement: SIGTERM stops the children that the seam started

`SigtermExport` SHALL stop the recorded children when its previous handler is `SIG_DFL` or None, and MUST NOT stop them when the previous handler is `SIG_IGN` or a callable. It SHALL call `refuse_new_children()` before the first signal, run the stop and the export on two daemon threads that share one deadline, and then do what the previous handler did. A stop that runs past the deadline MUST NOT delay the export.

#### Scenario: The default action stops the recorded children and still ends the process

- **WHEN** a test calls `SigtermExport(previous=signal.SIG_DFL)` with SIGTERM, with `signal.signal` and `signal.raise_signal` replaced by one recorder, and a fake process runner that holds a live child
- **THEN** the fake records SIGTERM for the child before the recorder gets `signal.raise_signal(signal.SIGTERM)`, the telemetry export runs inside the deadline, and the recorder gets `signal.signal(signal.SIGTERM, signal.SIG_DFL)` before it gets `signal.raise_signal(signal.SIGTERM)`

#### Scenario: An ignored or handled signal keeps the children

- **WHEN** a test calls `SigtermExport` with `previous=signal.SIG_IGN` or with a recording callable, and a fake runner that holds a live child
- **THEN** the fake records no signal for the child, and a later `run_subprocess` call on the fake starts a child

### Requirement: A child start after the stop begins is refused

`refuse_new_children()` SHALL set a stopping flag of the module that holds the seam. After it runs, `run_subprocess`, `run_subprocess_async`, `spawn_sandbox` and `spawn_attached` SHALL raise `SubprocessError` with the new `ToolErrorMessages` text and SHALL start no child. `reset_child_stop()` SHALL clear the registry and the flag, and the hermetic floor SHALL call it after each test.

#### Scenario: A refused child start

- **WHEN** a test calls `refuse_new_children()` and then calls each of the four seam methods on the fake runner
- **THEN** each call raises `SubprocessError` with the new message, and the fake records no start

#### Scenario: A reset allows a child again

- **WHEN** a test calls `refuse_new_children()`, then `reset_child_stop()`, and then `run_subprocess`
- **THEN** the call starts a child

### Requirement: The attempt handler stops the children that worker threads started

`_raise_killed` SHALL set `SIG_DFL` first, then call `stop_children(signal.SIGTERM)`, then raise `AttemptKilled`. The attempt path SHALL NOT call `refuse_new_children()`, so a child that starts after the kill still runs, as the check-in of the stage prepare phase needs.

#### Scenario: A worker child stops before the kill and a later child runs

- **WHEN** a worker thread holds a live fake child from `spawn_sandbox`, and SIGTERM arrives inside `sigterm_raises`
- **THEN** the fake records SIGTERM for that child before `AttemptKilled` reaches the caller, and a `run_subprocess` call after the kill starts a child
