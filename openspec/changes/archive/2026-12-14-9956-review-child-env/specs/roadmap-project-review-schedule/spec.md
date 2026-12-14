# roadmap-project-review-schedule Specification

## MODIFIED Requirements

### Requirement: Review child start
`devops roadmap review due --run` SHALL start the review of each due week or version window with the interpreter of the parent, `-P` and `-m devops_cli.entry`, in the clone of the reviewed repository. No module of the clone SHALL take the place of a module that the child imports. The child SHALL get the environment of the parent, with the GitHub App key, the model key and the store keys.

#### Scenario: Help of the review child in a clone with a planted module
- **WHEN** a test runs the argv that `execute_due_review` gives its runner, with `--help` after `review run`, in a fresh interpreter in the given working folder, and that folder holds a `typer.py` that exits on import
- **THEN** the child exits 0 and prints the usage of `devops roadmap review run`

#### Scenario: The review child gets the credentials of its parent
- **WHEN** the environment of the parent holds `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY`, `DEVOPS_CLI_AI_API_KEY`, `DEVOPS_CLI_ROADMAP_STATE_PASSWORD`, `DEVOPS_CLI_STORE_ACCESS_KEY_ID` and `DEVOPS_CLI_STORE_SECRET_ACCESS_KEY`, and `execute_due_review` starts the child
- **THEN** the environment that the process runner builds for the child holds each of these variables with the value of the parent
