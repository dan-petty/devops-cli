## MODIFIED Requirements

### Requirement: uv picks the interpreter of each checkout
The `runner` stage SHALL set `UV_PYTHON_DOWNLOADS` to `never` and SHALL set no `UV_PYTHON`, so uv picks an interpreter of the devtools image from the `.python-version` and the `requires-python` of each checkout. The `.python-version` of the project SHALL name the Python minor and no patch, so a patch update of the Python in the devtools image keeps an interpreter that fits. The shell of a step SHALL get `UV_PYTHON` when the process of the job holds it.

#### Scenario: uv finds an interpreter
- **WHEN** CI runs the bootstrap of a Job and then `uv run ruff --version` in a copy of the checkout, in the runner image with a read-only root, a tmpfs home, no capability and no new privileges
- **THEN** the command prints the ruff version of `uv.lock` and exits 0

#### Scenario: A checkout that excludes the Python of the image venv
- **WHEN** `smoke.Dockerfile` target `runner-smoke` runs the bootstrap and then `uv run --frozen` with no network in a project that requires Python 3.15
- **THEN** both exit 0, and the program runs Python 3.15

#### Scenario: A patch update of the devtools image
- **WHEN** `smoke.Dockerfile` target `runner-smoke` runs `uv sync --locked --group dev` in the runner image with `UV_PYTHON_DOWNLOADS=never` and the devtools image holds a Python 3.15 patch that differs from an earlier one
- **THEN** the command exits 0, because `.python-version` names `3.15` and uv picks the interpreter of the image
