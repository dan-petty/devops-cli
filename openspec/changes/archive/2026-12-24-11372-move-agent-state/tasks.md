# Tasks

## 1. Export the state

- [x] 1.1 Write `tests/commands/test_devcontainer_export_state.py`, and see each test fail
  - Verification: `$ uv run pytest -n 4 tests/commands/test_devcontainer_export_state.py`
- [x] 1.2 Add `STATE_ROWS`, `collect_state` and `write_archive` in `src/devops_cli/devcontainer/agent_state.py`, and the command `export-state`
  - Verification: `$ uv run pytest -n 4 tests/commands/test_devcontainer_export_state.py`

## 2. Import the state

- [x] 2.1 Write `tests/commands/test_devcontainer_import_state.py`, and see each test fail
  - Verification: `$ uv run pytest -n 4 tests/commands/test_devcontainer_import_state.py`
- [x] 2.2 Add `read_archive`, `plan_import` and `apply_import`, and the command `import-state` with `--map`
  - Verification: `$ uv run pytest -n 4 tests/commands/test_devcontainer_import_state.py`

## 3. Documents

- [x] 3.1 Add the section "Move to a new workstation" to `docs/DEVCONTAINER_USAGE.md`, and generate the command reference
  - Verification: `$ uv run devops docs check`

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
