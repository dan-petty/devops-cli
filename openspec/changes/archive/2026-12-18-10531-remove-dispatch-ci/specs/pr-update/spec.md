## ADDED Requirements

### Requirement: update-branch has no dispatch option
`devops pr update-branch` SHALL NOT register a `--dispatch-ci` option.

#### Scenario: The help text lacks the option
- **WHEN** a test runs `devops pr update-branch --help`
- **THEN** the output does not contain `--dispatch-ci`.
