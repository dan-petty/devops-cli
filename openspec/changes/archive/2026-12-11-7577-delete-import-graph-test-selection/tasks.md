# Tasks: Delete the Import-Graph Test Selection (#7577)

## 1. Remove selector and relocate helpers

- [x] 1.1 Move `shard_test_files`, `directory_modules`, `is_test_module`, and `recorded_durations` into `src/devops_cli/core/test_shards.py`.
- [x] 1.2 Move `defines_fixture_or_hook` and its private AST helpers into `tests/support/bootstrap.py`.
- [x] 1.3 Change `devops test run --changed` in `src/devops_cli/commands/test_cmd.py` to pass `--testmon` with no test path, and update `.github/workflows/service-image-test.yml` and `src/devops_cli/core/test_durations.py`.
- [x] 1.4 Delete `src/devops_cli/core/test_selection.py` and `tests/core/test_test_selection.py`; move `.testmondata` ignore test to `tests/core/test_testmon_data.py` and update `tests/commands/test_test_runner.py`, `tests/core/test_test_selection_shards.py`, and `tests/core/test_test_durations.py`.

## 2. Documentation and checks

- [x] 2.1 Update `src/devops_cli/lang/en/help.py` and `docs/TESTING.md`, regenerate `docs/commands/test.md` and `docs/CLI_REFERENCE.md`, and verify with `devops docs check`, `actionlint`, `zizmor`, and pytest.
