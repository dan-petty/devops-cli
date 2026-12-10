## ADDED Requirements

### Requirement: The span of a failed command names the error that its exit wraps
When a command ends with an exit (`typer.Exit` or `SystemExit`) that it raised from an error or while it handled an error, the span of the command SHALL hold the class of that error in `error.type` and its masked message in `error.message` and `cli.error`. The span of its command group SHALL hold the same `error.type`. No exported span SHALL hold a token of the message.

#### Scenario: An exit from an error whose message holds a token
- **WHEN** a command of the group `stub` raises `typer.Exit(1)` from a `ValueError` whose message holds a GitHub token
- **THEN** the span `cli.leak` holds the `error.type` `ValueError`, and the message with the masked token in `error.message`, `cli.error` and the status description
- **AND** the span `cli.stub` holds the `error.type` `ValueError`, and no exported span holds the token

### Requirement: The span of an exit with no error holds no message
When a command ends with an exit that wraps no error, the spans of the command and of its command group SHALL hold the `error.type` `_OTHER`, and no `error.message` or `cli.error`.

#### Scenario: An exit with no error
- **WHEN** a command of the group `stub` prints its cause and raises `typer.Exit(1)` with no error
- **THEN** the spans `cli.bare` and `cli.stub` hold the `error.type` `_OTHER`, and no `error.message` or `cli.error`
