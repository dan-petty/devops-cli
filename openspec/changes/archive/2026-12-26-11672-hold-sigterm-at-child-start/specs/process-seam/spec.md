## RENAMED Requirements

- FROM: `### Requirement: SigintHold preserves SIG_IGN for parent and child processes`
- TO: `### Requirement: SignalHold preserves SIG_IGN for parent and child processes`

## MODIFIED Requirements

### Requirement: SignalHold preserves SIG_IGN for parent and child processes
When the current disposition of a signal is `signal.SIG_IGN`, `SignalHold.start()` SHALL leave `signal.SIG_IGN` installed rather than installing a Python handler, so child processes started via `run_subprocess` inherit `SIG_IGN` across `exec()`.

#### Scenario: Child inherits SIG_IGN while parent ignores SIGINT
- **WHEN** a process with `SIGINT` or `SIGTERM` set to `SIG_IGN` starts a child via `run_subprocess`
- **THEN** the disposition is `SIG_IGN` during the start of the child, and the parent keeps `SIG_IGN` after the call
