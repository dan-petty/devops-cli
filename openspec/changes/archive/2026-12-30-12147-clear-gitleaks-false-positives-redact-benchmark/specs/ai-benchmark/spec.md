## ADDED Requirements

### Requirement: The benchmark runner redacts failed task text

The benchmark runner SHALL pass the text of a failed task through `redact_text()` before it logs that text, and SHALL return that redacted text in the response of the task.

#### Scenario: A failed task holds a credential

- **WHEN** the benchmark runner runs a task whose client raises an exception with a synthetic GitHub token in its text
- **THEN** the log record of the failure and the `response` of the returned task result hold the masked form of the token and no part of its value
