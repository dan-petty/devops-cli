## MODIFIED Requirements

### Requirement: Ruff refuses a new swallowed error
The hook `ruff-check` SHALL apply Ruff's `BLE001`, `S110` and `S112` to each Python file of the repository. `[tool.ruff.lint.per-file-ignores]` of `pyproject.toml` SHALL hold no entry for these rules, and each line that had a hit when #8409 selected them SHALL carry a `# noqa` with the codes that it had. The advisory of `devops review` SHALL report a new hit in each file. `RUF100` SHALL report a `# noqa` whose hit is gone, and the `--fix` of the hook SHALL remove it.

#### Scenario: A new module swallows an error
- **WHEN** a person runs `uv run ruff check --config pyproject.toml --stdin-filename src/devops_cli/new_module.py -` on a module with a `try` block whose `except Exception` holds only `pass`
- **THEN** Ruff reports `BLE001` and `S110` and exits 1

#### Scenario: A blind except in a file that the table listed
- **WHEN** a person runs `uv run ruff check --config pyproject.toml --stdin-filename src/devops_cli/github/secrets.py -` on a module with a `try` block whose `except Exception` holds only `pass`
- **THEN** Ruff reports `BLE001` and `S110` and exits 1

#### Scenario: The advisory of a review reports a new blind except
- **WHEN** a person runs `uv run ruff check --output-format=sarif --extend-select=BLE001 --stdin-filename src/devops_cli/github/secrets.py -` on that module, as the Ruff scanner of `devops review` builds its command
- **THEN** the SARIF holds a `BLE001` result at line 3

#### Scenario: A noqa whose hit is gone
- **WHEN** a person runs `uv run ruff check --config pyproject.toml --select RUF100` on a file whose line `x = 1  # noqa: BLE001` has no hit
- **THEN** Ruff reports the unused `# noqa` and exits 1, and `uv run ruff check --config pyproject.toml --select RUF100 --fix` removes it

#### Scenario: The tree passes
- **WHEN** a person runs `uv run pre-commit run ruff-check --all-files`
- **THEN** the command exits 0
