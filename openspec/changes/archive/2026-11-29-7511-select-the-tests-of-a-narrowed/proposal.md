# Proposal: #7511

## Why
`devops ci test` maps changed files onto covering test modules through an internal import-graph and coverage-index selector (`src/devops_cli/core/test_selection.py` and `src/devops_cli/core/coverage_index.py`), running every test in those modules even when `pytest-testmon` can select only the tests affected by edits since the last recorded run. Before deleting the internal path-to-test selector (deferred to #7577 and #7578, because pre-start callers such as `plan_tests` and `devops test run --changed` need a path list and CI does not yet cache `.testmondata`), `devops ci test` can pass `--testmon` on narrowed source runs and `--testmon-noselect` on trigger and fallback full runs.

## What Changes
- **ADD** `pytest-testmon==2.4.1` to `[dependency-groups] dev` in `pyproject.toml` and update `uv.lock` so `--testmon` and `--testmon-noselect` are available in the locked environment.
- **CHANGE** `.gitignore` to ignore `.testmondata` (and its SQLite sidecar files).
- **CHANGE** `devops ci test` in `src/devops_cli/commands/ci.py`:
  - Add `--testmon` to the pytest command when mapping a source/helper path to covering test modules.
  - Add `--testmon-noselect` (without `--testmon`) when a changed path triggers a full run or when selection falls back to the full suite.
  - Omit both `--testmon` and `--testmon-noselect` when running explicit test modules/directories directly, on every `--repeat` run, during `--collect-only` worker sizing, or when no path arguments are given.
- **ADD** unit tests in `tests/commands/test_test_selection.py` verifying all seven requirements via `record_spawns`, `git check-ignore -q .testmondata`, and `uv run pytest --help`.

## Capabilities

### Modified Capabilities
- `ci-test-selection`: Add `pytest-testmon` `--testmon` / `--testmon-noselect` flags for source-mapped, trigger, and fallback runs, keep direct test targets and `--repeat` runs unnarrowed, ignore `.testmondata`, and lock `pytest-testmon`.

## Impact
- `pyproject.toml`, `uv.lock`, `.gitignore`, `src/devops_cli/commands/ci.py`, `tests/commands/test_test_selection.py`

## Feasibility
Confirmed: `pytest-testmon==2.4.1` installs cleanly under Python 3.14, exposes `--testmon` and `--testmon-noselect` in `uv run pytest --help`, and leaves all 110 existing `tests/commands/test_test_selection.py` tests passing. Deletion of `core/test_selection.py` and CI cache wiring remain deferred to #7577 and #7578.

## Existing Tool Considered
`pytest-testmon` (MIT, v2.4.1, https://github.com/tarpas/pytest-testmon) selects tests affected by working-tree changes using `.testmondata` coverage data. Because `pytest-testmon` compares its database against the working tree and takes no list of changed paths, `select_tests_for_sources` remains as the path-to-test filter alongside `CONST_FULL_RUN_TRIGGER_NAMES` while testmon narrows execution.
