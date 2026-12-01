## MODIFIED Requirements

### Requirement: The hook commands of a Job lock nothing
The Job SHALL start each `pre-commit` command with `uv run --frozen` when the checkout holds `uv.lock`, and SHALL start the `pre-commit` on PATH when it holds none. So the install of the hook environments and the hook stages write no `uv.lock` and need no lock file.

#### Scenario: The install of the hook environments on a stale lock
- **WHEN** the implement Job or the model fix of fix-checks installs the hook environments in a worktree whose `uv.lock` does not match `pyproject.toml`
- **THEN** the command is `uv run --frozen pre-commit install-hooks --config <config>`, and `uv.lock` stays as it is

#### Scenario: The install of the hook environments with no lock file
- **WHEN** the implement Job installs the hook environments in a worktree that holds `pyproject.toml` and no `uv.lock`
- **THEN** the command is `pre-commit install-hooks --config <config>`, and no `uv` command runs

## ADDED Requirements

### Requirement: The runner image holds pre-commit
`RUNNER_TOOLS` SHALL name `pre-commit` as a tool of the devtools image, so the check of the image runs it.

#### Scenario: The check of the image
- **WHEN** `python -m devops_cli.roadmap.runner_tools` runs with no checkout
- **THEN** it runs `pre-commit --version`
