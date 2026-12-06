## MODIFIED Requirements

### Requirement: In-process tool errors return masked first line and log warning by tool
`InProcessDispatcher` SHALL handle non-`SystemExit` exceptions from runner calls and `Result.exception`, preserving prior output, returning `In-process execution error: <Class>: <masked_first_line>` (masked via `mask_secrets`, capped at 200 chars), and logging one warning with the tool label and class only.

#### Scenario: Dispatcher returns masked bounded first line and logs warning
- **WHEN** `InProcessDispatcher.dispatch` invokes `devops gh pr view` and raises `ValueError` carrying a secret or more than 200 characters
- **THEN** the returned error masks secrets before slicing to 200 characters, and one warning record names `gh` and `ValueError` without repeating the message

#### Scenario: Command callback raises an exception with a secret
- **WHEN** `InProcessDispatcher.dispatch` runs a command callback that raises `RuntimeError` containing a secret
- **THEN** it returns exit code `1` with `In-process execution error: RuntimeError: <masked_first_line>` hiding the secret and emits one warning record naming the tool label and `RuntimeError` without any message text

#### Scenario: Command callback writes output before raising
- **WHEN** a command callback writes output and then raises `RuntimeError`
- **THEN** `InProcessDispatcher.dispatch` returns exit code `1` containing both the captured output and `In-process execution error: RuntimeError: ...`

#### Scenario: Normal non-zero exit keeps output and logs no warning
- **WHEN** a command exits via `typer.Exit(code=2)` storing `SystemExit` in `Result.exception`
- **THEN** `InProcessDispatcher.dispatch` returns exit code `2` and the command's output without emitting an execution error or warning
