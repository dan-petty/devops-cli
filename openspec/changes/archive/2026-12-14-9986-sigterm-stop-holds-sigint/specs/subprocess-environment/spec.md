# subprocess-environment Specification

## ADDED Requirements

### Requirement: The stop of SigtermExport holds SIGINT

The stop of `SigtermExport` SHALL hold SIGINT from its start until it has sent SIGTERM again. So a Ctrl+C during the stop cuts off no step: the SIGKILL, the removal of the folders, the wait for the export, `SIG_DFL` and the reset of the guard. The handler SHALL send a held SIGINT again only when the process lives on after its SIGTERM.

#### Scenario: A Ctrl+C during the stop of a child that ignores SIGTERM

- **WHEN** a fresh interpreter with the handler runs a child that ignores SIGTERM, and the test sends SIGTERM and then SIGINT during the stop
- **THEN** the interpreter ends by SIGTERM after the stop sent SIGKILL to the child and its grandchild, and no private folder stays

#### Scenario: A Ctrl+C during the wait for the export

- **WHEN** a test holds the metrics export of the OTLP fake, calls `SigtermExport(previous=signal.SIG_DFL)` with the recorder, and sends SIGINT during the wait
- **THEN** the handler raises nothing, the recorder gets `SIG_DFL`, SIGTERM and then SIGINT, and a second call of the handler runs the stop again

## MODIFIED Requirements

### Requirement: A fault or a second SIGTERM in the stop of SigtermExport still ends the process

A second SIGTERM during the stop of `SigtermExport` MUST NOT start a second stop. A fault of the export start or of the stop SHALL go to `sys.excepthook`, and then leave the handler. The stop SHALL still run when the export thread does not start. The handler SHALL still set `SIG_DFL`, send SIGTERM again and reset its guard, so a later call of the handler runs the whole stop again.

#### Scenario: A fault of the handler still ends the process

- **WHEN** a test calls `SigtermExport(previous=signal.SIG_DFL)` with SIGTERM, the same recorder and a fake process runner that holds a live child
- **AND** the export thread does not start, or the stop of the fake raises an error
- **THEN** `sys.excepthook` gets the error, and the error leaves the handler
- **AND** the fake records SIGTERM for the child, and the recorder gets `signal.signal(signal.SIGTERM, signal.SIG_DFL)` and then `signal.raise_signal(signal.SIGTERM)`
- **AND** a second call of the handler runs the stop again and makes the same two calls of the recorder
