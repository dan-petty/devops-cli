## MODIFIED Requirements

### Requirement: The hook commands of a Job lock nothing
The Job SHALL start each `pre-commit` command with `uv run --frozen` when the checkout holds `uv.lock`, and SHALL start it with `uv tool run --from pre-commit==4.7.0` when the checkout holds no `uv.lock`. So the install of the hook environments and the hook stages write no `uv.lock` and need no lock file.

#### Scenario: The install of the hook environments on a stale lock
- **WHEN** the implement Job or the model fix of fix-checks installs the hook environments in a worktree whose `uv.lock` does not match `pyproject.toml`
- **THEN** the command is `uv run --frozen pre-commit install-hooks --config <config>`, and `uv.lock` stays as it is

#### Scenario: The install of the hook environments with no lock file
- **WHEN** the implement Job installs the hook environments in a worktree that holds `pyproject.toml` and no `uv.lock`
- **THEN** the command starts with `uv tool run --from pre-commit==4.7.0 pre-commit install-hooks`, holds no `--frozen` argument, and runs no `uv sync` and no `uv lock`

#### Scenario: A checkout with optional dependencies and no dev group
- **WHEN** the implement Job runs a hook stage in a worktree that declares pre-commit only in optional dependencies and holds no `uv.lock`
- **THEN** the command uses `uv tool run --from pre-commit==4.7.0` and holds no `--group dev` argument
