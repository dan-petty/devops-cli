# docs-cli-reference Delta Specification

## ADDED Requirements

### Requirement: Command resolver detects invalid option choices
`resolve_devops_argv` (`src/devops_cli/core/command_resolver.py`) SHALL emit a `CommandReferenceDefect.INVALID_CHOICE` finding naming both the option flag and invalid literal choice value when a documented command passes a literal value outside an option's finite choice or `Enum` set, while ignoring `ArgvPlaceholder` tokens. Repository documents and workflow skills MUST pass `uv run devops docs check` with zero references to removed close or edit flags.

#### Scenario: Documented close command with invalid choice is rejected
- **WHEN** `resolve_devops_argv` resolves `["gh", "issue", "close", "1", "--reason", "not-planned"]`
- **THEN** it returns a `CommandReferenceDefect.INVALID_CHOICE` finding whose token and description name `--reason` and `not-planned`, while `["gh", "issue", "close", "1", "-r", "not planned"]` returns `None`
