## MODIFIED Requirements

### Requirement: SIGTERM stops the children that the seam started

`SigtermExport` SHALL stop the recorded children when its previous handler is `SIG_DFL` or None. It MUST NOT stop them when the previous handler is `SIG_IGN` or a callable. To stop, it SHALL call `refuse_new_children()` and start the export on a daemon thread. Then it SHALL run the stop on the thread of the handler, which is the main thread. It SHALL wait for the export until `_EXPORT_SECONDS` after its start, and only then set `SIG_DFL` and send SIGTERM again.

#### Scenario: The default action stops the recorded children and still ends the process

- **WHEN** a test calls `SigtermExport(previous=signal.SIG_DFL)` with SIGTERM, with `signal.signal` and `signal.raise_signal` replaced by one recorder, and a fake process runner that holds a live child
- **THEN** the fake records SIGTERM for the child before the recorder gets `signal.raise_signal(signal.SIGTERM)`, the telemetry export runs inside `_EXPORT_SECONDS`, and the recorder gets `signal.signal(signal.SIGTERM, signal.SIG_DFL)` before it gets `signal.raise_signal(signal.SIGTERM)`

#### Scenario: The handler stops the children on the main thread

- **WHEN** a test calls `SigtermExport(previous=signal.SIG_DFL)` on the main thread with SIGTERM and the same recorder
- **AND** a fake process runner holds a live child and records the thread of each `stop_children` call
- **THEN** the fake records one stop on the main thread, before the recorder gets `signal.signal(signal.SIGTERM, signal.SIG_DFL)` and then `signal.raise_signal(signal.SIGTERM)`

#### Scenario: A child that ignores SIGTERM does not outlive the interpreter

- **WHEN** a test starts a fresh interpreter that calls `install_sigterm_export()` and runs a `sh` child with `private_tmpdir=True`
- **AND** the child and its grandchild in another session ignore SIGTERM, and the child records each SIGTERM in a file
- **AND** the test sends SIGTERM to the interpreter once the child wrote its pid
- **AND** in a second case, the test sends one more SIGTERM once the file holds the first, and the child still runs after that send
- **THEN** the interpreter ends with `-SIGTERM`
- **AND** the child and its grandchild have ended, and the child recorded one SIGTERM
- **AND** the private folder of the child does not exist

#### Scenario: An ignored or handled signal keeps the children

- **WHEN** a test calls `SigtermExport` with `previous=signal.SIG_IGN` or with a recording callable, and a fake runner that holds a live child
- **THEN** the fake records no signal for the child, and a later `run_subprocess` call on the fake starts a child

### Requirement: The stop of the recorded children removes the open private folders

`stop_children()` SHALL remove each private `TMPDIR` folder of a call that has not ended, after it stops the recorded children. It SHALL remove them also when it finds no live child. `SigtermExport` SHALL send SIGTERM again only after this stop returns. So a SIGTERM that `SigtermExport` handles SHALL remove the open folders before the process ends, also when a child outlives the stop grace.

#### Scenario: SIGTERM of a devops-cli process removes the folder of its child

- **WHEN** a test starts a fresh interpreter that calls `install_sigterm_export()`
- **AND** the interpreter calls `run_subprocess` with `private_tmpdir=True` and one line of input for a `sh` child that reads that line, writes its `TMPDIR` to a file and runs `sleep`
- **AND** the test sends SIGTERM to the interpreter once the file holds the path
- **THEN** the interpreter ends with `-SIGTERM`
- **AND** the folder was in the temporary folder of the test, and the folder does not exist

#### Scenario: A stop removes the folder of a call that has not ended

- **WHEN** a worker thread calls `run_subprocess` with `private_tmpdir=True` through `popen_answering`, with an answer that blocks until the test releases it
- **AND** the test calls `stop_children()` while the answer blocks
- **THEN** the folder does not exist when `stop_children()` returns
- **AND** the call of the worker ends after the release

## ADDED Requirements

### Requirement: A fault or a second SIGTERM in the stop of SigtermExport still ends the process

A second SIGTERM during the stop of `SigtermExport` MUST NOT start a second stop. A fault of the export start or of the stop SHALL go to `sys.excepthook`, and then leave the handler. The stop SHALL still run when the export thread does not start. The handler SHALL still set `SIG_DFL` and send SIGTERM again, so a later SIGTERM runs the whole stop again.

#### Scenario: A fault of the handler still ends the process

- **WHEN** a test calls `SigtermExport(previous=signal.SIG_DFL)` with SIGTERM, the same recorder and a fake process runner that holds a live child
- **AND** the export thread does not start, or the stop of the fake raises an error
- **THEN** `sys.excepthook` gets the error, and the error leaves the handler
- **AND** the fake records SIGTERM for the child, and the recorder gets `signal.signal(signal.SIGTERM, signal.SIG_DFL)` and then `signal.raise_signal(signal.SIGTERM)`
- **AND** a second call of the handler runs the stop again and makes the same two calls of the recorder

### Requirement: The flush of the SIGTERM export ends before the handler stops waiting for it

In each branch, `SigtermExport` SHALL give the flush of the export a deadline `_EXPORT_MARGIN_SECONDS` before the end of its wait for the export. The deadline SHALL count from the start of the handler, also when the export thread first counts the command in flight. So the wait never cuts off a flush that keeps to its bound.

#### Scenario: The flush of the export ends before the wait of the handler

- **WHEN** a test holds each metrics export of the OTLP fake, and another flush holds the tracer for 0.5 s
- **AND** the test calls `SigtermExport` with `previous=signal.SIG_DFL` or with `previous=signal.SIG_IGN`
- **THEN** the export thread of the handler has ended when the handler returns
