## ADDED Requirements

### Requirement: No SIGTERM handler waits on a lock of the child registry

The registries of the recorded children and of the open private folders, and the stopping flag, SHALL have no lock. Each read SHALL be one `dict.copy()`, and each write one store, `pop` or `clear`. `_private_tmpdir` SHALL remove its folder before it drops its record. So `SigtermExport` and `_raise_killed` SHALL stop the recorded children and remove the open folders also when SIGTERM comes while the main thread writes a registry.

#### Scenario: SigtermExport runs while the main thread removes a registry entry

- **WHEN** a test starts a fresh interpreter that calls `install_sigterm_export()`
- **AND** a worker thread of the interpreter runs a `sh` child with `private_tmpdir=True`, and the child and its grandchild in another session ignore SIGTERM
- **AND** the interpreter puts a `dict` subclass in place of `_LIVE_CHILDREN` or `_PRIVATE_TMPDIRS`, whose first `pop` on the main thread removes the entry and then calls `signal.raise_signal(signal.SIGTERM)`
- **AND** the main thread then calls `run_subprocess(["sh", "-c", ":"], private_tmpdir=True)`
- **THEN** the interpreter ends with `-SIGTERM`
- **AND** the child and its grandchild have ended, and the child recorded one SIGTERM
- **AND** the temporary folder of the test holds no entry with the prefix `CONST_CHILD_TMPDIR_PREFIX`

#### Scenario: The attempt handler runs while the main thread removes a registry entry

- **WHEN** the same interpreter makes the main-thread call inside `sigterm_raises()` in place of `install_sigterm_export()`, and exits with the `exit_status` of the `AttemptKilled` that it catches
- **THEN** the interpreter exits with 143
- **AND** the child and its grandchild have ended, and the child recorded one SIGTERM
- **AND** the temporary folder of the test holds no entry with the prefix `CONST_CHILD_TMPDIR_PREFIX`

## MODIFIED Requirements

### Requirement: A child start after the stop begins is refused

`refuse_new_children()` SHALL set a stopping flag of the module that holds the seam, with one store and no lock. So a SIGTERM handler can call it at any point of the main thread. After it runs, `run_subprocess`, `spawn_sandbox` and `spawn_attached` SHALL raise `SubprocessError` with the new `ToolErrorMessages` text and SHALL start no child. `reset_child_stop()` SHALL clear the registry and the flag, and the hermetic floor SHALL call it after each test.

#### Scenario: A refused child start

- **WHEN** a test calls `refuse_new_children()` and then calls each of the three seam methods on the fake runner
- **THEN** each call raises `SubprocessError` with the new message, and the fake records no start

#### Scenario: A reset allows a child again

- **WHEN** a test calls `refuse_new_children()`, then `reset_child_stop()`, and then `run_subprocess`
- **THEN** the call starts a child
