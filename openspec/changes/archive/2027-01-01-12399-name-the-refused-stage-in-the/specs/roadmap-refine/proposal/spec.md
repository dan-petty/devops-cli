# Spec Delta

## ADDED Requirements

### Requirement: The hook stage refusal names the stage of the command and the stages of the hook

The failure text of the form check `unrunnable_command` for a `pre-commit run` command whose hook
of the `.pre-commit-config.yaml` does not run in its stage SHALL name the stage of the command and
the stages of the hook. A command with no `--hook-stage` SHALL name `pre-commit`. The text SHALL
name the way out for a change that adds the stage. The check SHALL still fail such a command.

#### Scenario: A command in the stage pre-push of a hook of the stage manual

- **WHEN** `unrunnable_commands` reads a criterion that names `` `pre-commit run openspec-archived --hook-stage pre-push` ``, with the hook `openspec-archived` in the stage `manual` only
- **THEN** the failure text holds `the hook does not run in the stage pre-push`, holds `--hook-stage manual`, and holds that a change that adds the stage uses another command that proves the criterion, for example the command that CI runs

#### Scenario: A command with no hook stage

- **WHEN** `unrunnable_commands` reads a criterion that names `` `pre-commit run openspec-archived` ``, with the hook `openspec-archived` in the stage `manual` only
- **THEN** the failure text holds `the hook does not run in the stage pre-commit`
