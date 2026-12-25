# Tasks

## 1. Refuse a missing new path and name target memory folders

Kind: behavior.

- [x] 1.1 Add failing tests in `tests/commands/test_devcontainer_import_state.py` for a real import and a dry run with a mapped new path under `tmp_path` that is no directory: each run exits 1, names the path and writes no file. Adjust the existing valid-map tests to create each mapped new path as a directory under `tmp_path` and derive expected Claude Code and Kilo folder names from those paths. Verification: `$ uv run pytest -n 4 tests/commands/test_devcontainer_import_state.py`
- [x] 1.2 In `src/devops_cli/devcontainer/agent_state.py`, check each `move.new` with `Path(move.new).is_dir()` at the start of `plan_import` before `_move`, and add the error template `state_map_missing_new` to `src/devops_cli/lang/en/errors.py` naming the path and saying no file changed. Keep the old-path, collision and path-length errors. Verification: `$ uv run pytest -n 4 tests/commands/test_devcontainer_import_state.py`
- [x] 1.3 Add failing tests in `tests/commands/test_devcontainer_import_state.py` for the non-JSON output of a real import and a dry run: the output names each target Claude Code memory folder and Kilo memory folder that receives a planned note. Verification: `$ uv run pytest -n 4 tests/commands/test_devcontainer_import_state.py`
- [x] 1.4 Add the memory-folder helper to `src/devops_cli/devcontainer/agent_state.py` for the Claude Code and Kilo memory rows, add the message `import_state_memory_folder` to `src/devops_cli/lang/en/messages.py`, and print each unique sorted target memory folder in the non-JSON branch of `import_state` in `src/devops_cli/commands/devcontainer.py` for a run and a dry run. Keep the `--json` payload unchanged. Verification: `$ uv run pytest -n 4 tests/commands/test_devcontainer_import_state.py`
- [x] 1.5 Regenerate the command documentation after the message changes with `uv run devops docs generate`, and commit each generated document that changes. Verification: `$ uv run devops docs check`

## 2. Document the new check and output

Kind: other.

- [x] 2.1 In `docs/DEVCONTAINER_USAGE.md`, section "Move to a new workstation", state that each `--map` new path must be an existing folder on the workstation or the import exits 1 and writes no file, and that the non-JSON output of an import and a dry run names each target memory folder. Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the merge, run `uv run pytest -n 4 tests/commands/test_devcontainer_import_state.py` on `origin/main` and post one comment on #11578 that the import-state tests pass, including the refusal of a missing new path and the named target memory folders.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
