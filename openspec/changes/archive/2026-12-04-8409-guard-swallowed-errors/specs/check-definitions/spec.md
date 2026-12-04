## ADDED Requirements

### Requirement: Ruff refuses a new swallowed error
The hook `ruff-check` SHALL apply Ruff's `BLE001`, `S110` and `S112` to each Python file of the repository. `[tool.ruff.lint.per-file-ignores]` of `pyproject.toml` SHALL ignore these rules only in the files that had hits when #8409 selected them, and in each file only the rules that it had.

#### Scenario: A new module swallows an error
- **WHEN** a person runs `uv run ruff check --config pyproject.toml --stdin-filename src/devops_cli/new_module.py -` on a module with a `try` block whose `except Exception` holds only `pass`
- **THEN** Ruff reports `BLE001` and `S110` and exits 1

#### Scenario: The tree passes
- **WHEN** a person runs `uv run pre-commit run ruff-check --all-files`
- **THEN** the command exits 0

### Requirement: Ruff checks the log calls
The hook `ruff-check` SHALL apply Ruff's `LOG`, `G004`, `PLE1205` and `PLE1206` to each Python file of the repository, with no file ignored.

#### Scenario: A log message is an f-string
- **WHEN** a person runs `uv run ruff check --config pyproject.toml --stdin-filename src/devops_cli/new_module.py -` on a module that calls `log.warning(f"failed: {exc}")`
- **THEN** Ruff reports `G004` and exits 1
