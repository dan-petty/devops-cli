## RENAMED Requirements

- FROM: `### Requirement: The runner stage names its interpreter`
- TO: `### Requirement: uv picks the interpreter of each checkout`

## MODIFIED Requirements

### Requirement: uv picks the interpreter of each checkout
The `runner` stage SHALL set `UV_PYTHON_DOWNLOADS` to `never` and SHALL set no `UV_PYTHON`, so uv picks an interpreter of the devtools image from the `.python-version` and the `requires-python` of each checkout. The shell of a step SHALL get `UV_PYTHON` when the process of the job holds it.

#### Scenario: uv finds an interpreter
- **WHEN** CI runs the bootstrap of a Job and then `uv run ruff --version` in a copy of the checkout, in the runner image with a read-only root, a tmpfs home, no capability and no new privileges
- **THEN** the command prints the ruff version of `uv.lock` and exits 0

#### Scenario: A checkout that excludes the Python of the image venv
- **WHEN** `smoke.Dockerfile` target `runner-smoke` runs the bootstrap and then `uv run --frozen` with no network in a project that requires Python 3.15
- **THEN** both exit 0, and the program runs Python 3.15
