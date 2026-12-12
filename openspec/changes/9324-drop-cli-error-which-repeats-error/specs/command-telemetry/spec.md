## MODIFIED Requirements

### Requirement: Code gives the semantic convention name to a span that started
A caller of `SpanHandle.set_attribute` or `SpanHandle.set_attributes` SHALL give the semantic convention name, because the tracer cannot remove a name from a span that started.

#### Scenario: The span of a request to the REST app
- **WHEN** the app of `create_app` in `devops_cli.server.app` answers `GET /health` and its span goes to the `FakeCollector`
- **THEN** the span `HTTP GET /health` holds `http.response.status_code` 200 and no `http.status_code`

### Requirement: The span of a failed command names the error that its exit wraps
When a command ends with an exit (`typer.Exit` or `SystemExit`) that it raised from an error or while it handled an error, the span of the command SHALL hold the class of that error in `error.type` and its masked message in `error.message`. The span of its command group SHALL hold the same `error.type`. No exported span SHALL hold a token of the message.

#### Scenario: An exit from an error whose message holds a token
- **WHEN** a command of the group `stub` raises `typer.Exit(1)` from a `ValueError` whose message holds a GitHub token
- **THEN** the span `cli.leak` holds the `error.type` `ValueError`, and the message with the masked token in `error.message` and the status description
- **AND** the span `cli.leak` holds no `cli.error`, so it holds the message one time
- **AND** the span `cli.stub` holds the `error.type` `ValueError`, and no exported span holds the token
