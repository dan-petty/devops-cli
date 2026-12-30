# Spec Delta

## ADDED Requirements

### Requirement: Converge passes no color to each OpenTofu step

`_tofu` of `devops tf converge` SHALL pass `-no-color` to OpenTofu directly after the subcommand of the step, for each step that the run starts: `init`, `plan`, `show` and `apply`. OpenTofu v1.13.13 refuses `-no-color` before the subcommand with `Error: Failed to parse command-line options`.

#### Scenario: Each converge step runs OpenTofu with no color

- **WHEN** a test runs `devops tf converge` against a stubbed process edge and records the argument list of each `tofu` call
- **THEN** each recorded argument list holds `-no-color` directly after the subcommand of the step

### Requirement: A failed converge step keeps each OpenTofu error diagnostic

A failed step of `devops tf converge` SHALL put in the detail of its `TFConvergeError` each line that is not blank, from the first `Error:` line to the end of the output of OpenTofu. The detail therefore holds each message, each resource address of a `with` line and each paragraph that explains the message. It SHALL NOT put in the detail the output of the step only as the last five lines when the output holds an `Error:` line.

#### Scenario: OpenTofu reports two errors

- **WHEN** the output of a failed step holds two `Error:` diagnostics with their `with` lines and their source lines
- **THEN** the raised `TFConvergeError` holds both messages and both resource addresses

#### Scenario: The cause of the error follows the source line

- **WHEN** the output of a failed step holds an `Error:` line and a paragraph after the source lines that explains it
- **THEN** the raised `TFConvergeError` holds the paragraph

### Requirement: A converged step error holds no ANSI escape sequence

The detail of a failed step of `devops tf converge` SHALL hold no ANSI escape sequence, also when the output of OpenTofu holds color sequences.

#### Scenario: The output wraps the error in color sequences

- **WHEN** the output of a failed step wraps each `Error:` label, its message and its `with` line in ANSI escape sequences
- **THEN** the raised `TFConvergeError` holds those messages and addresses, and no `\x1b` character

### Requirement: A converged step detail is redacted

The detail of a failed step of `devops tf converge` SHALL pass through the masking of `DevOpsCLIError`, so a secret value or a URL userinfo in the output of OpenTofu reaches no part of the raised `TFConvergeError`.

#### Scenario: The output of the error holds a credential and a URL userinfo

- **WHEN** the output of a failed step holds an `Error:` diagnostic whose message holds a synthetic GitHub token, and an `Error:` diagnostic whose message holds a URL with a user and a password
- **THEN** the raised `TFConvergeError` holds the masked forms of the token and of the userinfo, and no part of their values

### Requirement: A failed converge step with no Error line keeps the last five lines

When the output of a failed step of `devops tf converge` holds no `Error:` line, the detail of the raised `TFConvergeError` SHALL be the last five lines of the output, with no ANSI escape sequence.

#### Scenario: OpenTofu stops with no Error line

- **WHEN** the output of a failed step holds no `Error:` line and several lines of text
- **THEN** the raised `TFConvergeError` holds the last five of those lines and no earlier line
