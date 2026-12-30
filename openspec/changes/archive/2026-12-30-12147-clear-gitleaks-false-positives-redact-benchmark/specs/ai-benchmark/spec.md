## ADDED Requirements

### Requirement: The benchmark runner redacts failed task text

The benchmark runner SHALL pass the text of a failed task through `redact_text()` before it logs that text, and SHALL return that redacted text in the response of the task. The log SHALL name the model by its position in the list of models and SHALL NOT hold the model name, because a wrong model value can hold a part of a URL with a password.

#### Scenario: A failed task holds a credential

- **WHEN** the benchmark runner runs a task whose client raises an exception with a synthetic GitHub token in its text
- **THEN** the log record of the failure and the `response` of the returned task result hold the masked form of the token and no part of its value

#### Scenario: A model name holds a password

- **WHEN** a task fails for the second model of the run, whose name holds a synthetic password
- **THEN** the log record names model 2 and holds no part of the name
