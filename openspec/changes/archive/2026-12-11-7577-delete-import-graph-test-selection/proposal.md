# Proposal: Delete the Import-Graph Test Selection (#7577)

## Why

`src/devops_cli/core/test_selection.py` (567 lines) is custom import-graph test selection code whose remaining need is covered by the installed open tool `pytest-testmon` (2.4.1, `.testmondata` ignored in `.gitignore`). Prior changes (#8071, #8578, #8404) removed all path-query callers (`plan_tests`, `devops ci`, `coverage_index`, `stage_change`).

## What Changes

- Delete `src/devops_cli/core/test_selection.py` and `tests/core/test_test_selection.py`.
- Move `shard_test_files`, `directory_modules`, `is_test_module`, and `recorded_durations` into `src/devops_cli/core/test_shards.py`.
- Move `defines_fixture_or_hook` and its private AST helpers into `tests/support/bootstrap.py`.
- Move `test_testmondata_is_listed_in_gitignore` into `tests/core/test_testmon_data.py`.
- Change `devops test run --changed` to pass `--testmon` to pytest with no test path of its own, and import `directory_modules` from `devops_cli.core.test_shards`.
- Update `.github/workflows/service-image-test.yml`, `src/devops_cli/core/test_durations.py`, `tests/core/test_test_selection_shards.py`, `tests/core/test_test_durations.py`, and `tests/commands/test_test_runner.py`.
- Update `docs/TESTING.md`, `src/devops_cli/lang/en/help.py`, `docs/commands/test.md`, and `docs/CLI_REFERENCE.md` to document `pytest --testmon`, `--testmon-nocollect`, and `--testmon-noselect`.

## Existing Tool Considered

`pytest-testmon` (2.4.1, already a project dependency) covers narrowed test selection from `.testmondata`. Zero custom selection code is written; only existing shard and bootstrap helpers move to their callers.
