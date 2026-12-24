## ADDED Requirements

### Requirement: The refine request lists the hooks of the commit

The request of the proposal step and the request of the investigation SHALL hold `precommit_hooks`, the hooks that the form check `unrunnable_command` reads from the `.pre-commit-config.yaml` of the commit. Each entry SHALL hold the `id` of the hook and its `stages`, which is an empty list when the config gives the hook no stage. The list SHALL be empty when the commit holds no config, or a config that does not parse.

#### Scenario: A commit with hooks

- **WHEN** a round refines an item at a commit whose config holds `kube-linter` in the stage `manual` and a remote hook `check-yaml` with no stage
- **THEN** each of the two requests holds `{"id": "kube-linter", "stages": ["manual"]}` and `{"id": "check-yaml", "stages": []}`

#### Scenario: A commit with no config

- **WHEN** a round refines an item at a commit with no `.pre-commit-config.yaml`
- **THEN** `precommit_hooks` is an empty list in each of the two requests

### Requirement: The refine instructions name no hook of one repository

The instructions of the proposal step and of the investigation SHALL point to `precommit_hooks` for a proof command, and SHALL name no hook in a `pre-commit run` command.

#### Scenario: A repository with no hook

- **WHEN** `unrunnable_commands` reads the instructions of each step with a table that holds only the placeholder `<id>`
- **THEN** it returns no line, and the instructions of each step hold `precommit_hooks`
