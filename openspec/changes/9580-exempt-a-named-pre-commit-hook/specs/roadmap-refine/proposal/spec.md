## MODIFIED Requirements

### Requirement: A command that a criterion adds or rejects needs no resolution

A `devops` command, or a hook that the `.pre-commit-config.yaml` of the commit does not hold, that the problem statement, or the name or the requirement of any criterion, names, one after a negation word and one that the mark `(target)` or `(example)` follows SHALL pass the form check `unrunnable_command`. A hook of the config that a command runs in a stage that it does not run in SHALL still fail.

#### Scenario: A command that the criterion adds or rejects

- **WHEN** `form_checks` reads a criterion whose requirement names `devops ci` *(example)*
- **THEN** it holds no `unrunnable_command`

#### Scenario: A hook that the requirement names

- **WHEN** `form_checks` reads a criterion that runs `pre-commit run sloth-render`, whose requirement names the hook `sloth-render`, with no such hook in the config
- **THEN** it holds no `unrunnable_command`, and the same command with no requirement that names the hook holds it

#### Scenario: A stage mismatch of a hook of the config

- **WHEN** `form_checks` reads a criterion that runs `pre-commit run kube-linter` in the stage `pre-commit`, whose requirement names `kube-linter`, with the hook in the stage `manual` only
- **THEN** it holds `unrunnable_command`
