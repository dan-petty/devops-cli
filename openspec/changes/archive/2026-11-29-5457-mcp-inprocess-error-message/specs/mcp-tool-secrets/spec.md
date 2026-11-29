## ADDED Requirements

### Requirement: In-process tool errors return masked first line and log warning by tool
`InProcessDispatcher` SHALL return `In-process execution error: <Class>: <masked_first_line>` (or `In-process execution error: <Class>` when empty) by masking the first line of the exception message with `mask_secrets` before bounding it to 200 characters, and SHALL emit one warning log record naming the tool label (or `unknown`) and exception class without logging the exception message.

#### Scenario: Dispatcher returns masked bounded first line and logs warning
- **WHEN** `InProcessDispatcher.dispatch` invokes `devops gh pr view` and raises `ValueError` carrying a secret or more than 200 characters
- **THEN** the returned error masks secrets before slicing to 200 characters, and one warning record names `gh` and `ValueError` without repeating the message
