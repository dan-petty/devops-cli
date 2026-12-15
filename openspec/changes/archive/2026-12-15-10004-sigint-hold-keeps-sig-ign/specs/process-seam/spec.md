## ADDED Requirements

### Requirement: SigintHold preserves SIG_IGN for parent and child processes
When the current `SIGINT` disposition is `signal.SIG_IGN`, `SigintHold.start()` SHALL leave `signal.SIG_IGN` installed rather than installing a Python handler, so child processes started via `run_subprocess` inherit `SIG_IGN` across `exec()`.

#### Scenario: Child inherits SIG_IGN while parent ignores SIGINT
- **WHEN** a process with `SIGINT` set to `SIG_IGN` enters `SigintHold.start()` and starts a child via `run_subprocess`
- **THEN** the child observes `signal.getsignal(signal.SIGINT) == signal.SIG_IGN` and the parent keeps `SIG_IGN` after `release()`
