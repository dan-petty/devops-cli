## ADDED Requirements

### Requirement: A command that does not start in time is a failed call
The agents of the implement, fix-checks and stage jobs SHALL give a `TimeoutError` of a file or shell tool of `Coder` to the model as a failed call, and the run SHALL continue. The text of the call SHALL say that the call has no result, that a command can have run in part, and that the model must read the state of the checkout. The call SHALL count toward the limits of the run, and with `error_class="timeout"` unless its finished event counted it. Each other tool error SHALL keep its behavior.

#### Scenario: One command does not start
- **WHEN** the host does not start the command of one `shell` or `grep` call in the grace period of the workspace
- **THEN** the model reads a failed call, the run ends with its next reply, and the report counts 1 call with the class `timeout`

#### Scenario: No command starts
- **WHEN** no command starts, the model calls `shell` each time, and `roadmap.implement.max_requests` is 3
- **THEN** the run ends with the class `limit_reached` and the limit `max_requests`
