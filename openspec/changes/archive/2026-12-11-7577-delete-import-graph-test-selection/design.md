# Design: Delete the Import-Graph Test Selection (#7577)

## Decisions

- **Delegate `--changed` to `pytest --testmon`**: `devops test run --changed` passes `--testmon` with no test path argument and runs no git diff/status subprocess.
- **Consolidate shard helpers in `src/devops_cli/core/test_shards.py`**: `shard_test_files`, `directory_modules`, `is_test_module`, and `recorded_durations` move to the existing shard entry-point module.
- **Keep `defines_fixture_or_hook` in `tests/support/bootstrap.py`**: Its sole caller lives in `tests/support/bootstrap.py`, importing constants lazily inside functions to preserve HOME isolation before `devops_cli` imports.
- **Preserve `.testmondata` ignore test in `tests/core/test_testmon_data.py`**: Deleting `tests/core/test_test_selection.py` keeps the `.gitignore` test in a dedicated file.
