# Spec Delta

## ADDED Requirements

### Requirement: Shell command class
Each `shell` tool call of a roadmap agent SHALL record a command class: the first word of its command, after `redact_text`, when it is in a fixed list, else `other`. The class SHALL be the span attribute `shell.command_class` and the label `command_class` of `devops_cli_roadmap_shell_calls_total`, with the labels `row`, `toolset` and `error_class`. No argument or output text SHALL be recorded.

#### Scenario: A known command
- **WHEN** a shell call runs `pytest -x tests/secret_path` and exits with 1
- **THEN** the counter has one count with `command_class` `pytest` and `error_class` `exit_nonzero`, and no label or attribute holds `secret_path`

#### Scenario: An unknown command
- **WHEN** a shell call runs a command that is not in the list
- **THEN** the class is `other`
