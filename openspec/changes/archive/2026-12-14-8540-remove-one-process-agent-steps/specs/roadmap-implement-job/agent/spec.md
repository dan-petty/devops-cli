## MODIFIED Requirements

### Requirement: Only a process with no GitHub credential installs the git hooks
The run SHALL run `pre-commit install --install-hooks`, with no list of hook types, only in the agent phase of a runner Job, which holds no GitHub credential, so the hook types of the repository apply. A process that holds a GitHub credential SHALL install no hook and SHALL run no hook of the checkout configuration. A failed install SHALL stop the item before the first model request.

#### Scenario: The agent phase
- **WHEN** the agent phase runs with a hook configuration
- **THEN** it runs `pre-commit install --install-hooks` before the first model request
