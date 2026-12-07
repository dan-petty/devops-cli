# Delta for roadmap-failure-taxonomy

## MODIFIED Requirements

### Requirement: A pure classifier
`classify_failure` SHALL map the error text, the exit status, the refusal of a tool, the name of the check and the log of the check to one class, and SHALL read no file, make no request and change no state. It SHALL NOT read the last message of the agent. Input that no rule matches SHALL be `ci_infra`.

#### Scenario: A provider error
- **WHEN** the text holds `ModelHTTPError: HTTP 503`
- **THEN** the class is `provider`

#### Scenario: The parser beats the provider
- **WHEN** the text holds the HTTP 400 of Ollama (`Ollama_chatException`)
- **THEN** the class is `parser`

#### Scenario: A signal exit status
- **WHEN** the exit status is 137
- **THEN** the class is `oom`, whatever the text says

#### Scenario: A check name with no sign in the log
- **WHEN** the text is "The check Test Job Duration failed." and the check is `Test Job Duration`
- **THEN** the class is `ci_infra`

#### Scenario: Fail-to-Pass Check name
- **WHEN** the check is `Fail-to-Pass Check` and no earlier rule matches
- **THEN** the class is `test`

#### Scenario: The log of a check
- **WHEN** the text is empty and the log of the check holds `ruff-check....Failed`
- **THEN** the class is `lint`

#### Scenario: A claim of the agent
- **WHEN** a test searches the fields of the evidence for the last message of the agent
- **THEN** it finds none, and a text that says "already implemented" in a stop for another cause gives that cause

#### Scenario: Unknown input
- **WHEN** the evidence is empty, or no rule matches
- **THEN** the class is `ci_infra`
