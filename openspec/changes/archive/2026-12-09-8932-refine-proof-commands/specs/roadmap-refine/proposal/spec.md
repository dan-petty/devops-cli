## ADDED Requirements

### Requirement: A criterion names only commands that run

The form check `unrunnable_command` SHALL fail a proposal whose criterion `when` or `then` names a `devops` command that the command tree does not take, in a code span or as `uv run devops ...` in plain text, or a `pre-commit run` command that names a hook that the `.pre-commit-config.yaml` of the commit does not hold, or a hook that does not run in the stage of the command. The failure SHALL name the part and the command, and the next request SHALL give it to the model.

#### Scenario: A deleted devops command

- **WHEN** `form_check_details` reads a criterion whose `when` is `uv run devops ci --check --only docs` runs
- **THEN** it names `acceptance_criteria[0].when` and the command `devops ci`, and `form_checks` holds `unrunnable_command`

#### Scenario: A hook of the stage manual

- **WHEN** `form_checks` reads a criterion that names `uv run pre-commit run kube-linter --all-files`, with the hook `kube-linter` in the stage `manual` only
- **THEN** it holds `unrunnable_command`, and the same command with `--hook-stage manual` passes

### Requirement: A command that a criterion adds or rejects needs no resolution

A command that the problem statement, or the name or the requirement of any criterion, names, a command after a negation word and a command that the mark `(target)` or `(example)` follows SHALL pass the form check `unrunnable_command`.

#### Scenario: A command that the criterion adds or rejects

- **WHEN** `form_checks` reads a criterion whose requirement names `devops ci`
- **THEN** it holds no `unrunnable_command`
