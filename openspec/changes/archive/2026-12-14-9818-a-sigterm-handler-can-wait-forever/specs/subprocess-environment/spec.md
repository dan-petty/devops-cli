## ADDED Requirements

### Requirement: No SIGTERM handler waits on a lock of the child registry

The registries of the recorded children and of the open private folders, and the stopping flag, SHALL have no lock. Each read SHALL be one `dict.copy()`, and each write one store, `pop` or `clear`. `_private_tmpdir` SHALL remove its folder before it drops its record. So `SigtermExport` and `_raise_killed` SHALL stop the recorded children and remove the open folders also when SIGTERM comes while the main thread writes a registry.

#### Scenario: SigtermExport runs while the main thread ends a call with a private folder

- **WHEN** a test starts a fresh interpreter that calls `install_sigterm_export()`
- **AND** a worker thread of the interpreter runs a `sh` child with `private_tmpdir=True`, and the child and its grandchild in another session ignore SIGTERM
- **AND** the main thread runs a child with `private_tmpdir=True` that moves a tree of 60,000 hard links into its private folder and then writes to a FIFO
- **AND** a thread of the interpreter reads the FIFO, waits a random time below 0.3 s and sends SIGTERM to the interpreter, while the main thread ends the call and removes the folder
- **THEN** the interpreter ends with `-SIGTERM`
- **AND** the child and its grandchild have ended, and the child recorded one SIGTERM
- **AND** the temporary folder of the test holds no entry with the prefix `CONST_CHILD_TMPDIR_PREFIX`

#### Scenario: The attempt handler runs while the main thread ends a call with a private folder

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
