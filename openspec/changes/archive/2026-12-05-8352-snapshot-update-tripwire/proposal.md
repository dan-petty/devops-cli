# Proposal: #8352

## Why
Running `pytest --snapshot-update` intentionally updates or deletes committed syrupy snapshot files, as documented in `docs/TESTING.md`. `tests/support/workspace_tripwire.py` flags those intended changes as `TRIPWIRE FAILURE: Workspace mutated during test run`, causing false failures during snapshot regeneration.

## What Changes
- Read syrupy's `update_snapshots` and `snapshot_dirname` options from `session.config.getoption(..., default=...)` in `pytest_sessionstart` (`tests/support/workspace_tripwire.py`).
- Pass `update_snapshots` and `snapshot_dirname` through `_tripwire_snapshot` into `evaluate_workspace_tripwire` and `check_tracked_diff`.
- When `update_snapshots` is true, skip modified or deleted tracked paths located inside a directory matching `snapshot_dirname` (default `__snapshots__`), while still reporting any other modified or deleted tracked file.
- Keep normal runs (`update_snapshots` false) strict for snapshot files too.
- Add `pytester` coverage in `tests/config/test_isolation_tripwire.py` for all four scenarios.

## Capabilities
- `test-workspace-tripwire`: Exempt tracked snapshot updates and deletions under the configured snapshot directory only when syrupy's `--snapshot-update` (`update_snapshots`) option is enabled.

## Impact
- `tests/support/workspace_tripwire.py`, `tests/config/test_isolation_tripwire.py`.

## Feasibility
Confirmed against `tests/support/workspace_tripwire.py:78-214`, `tests/config/test_isolation_tripwire.py`, `tests/conftest.py:1338-1344`, and `syrupy` 7.0.3 options (`update_snapshots`, `snapshot_dirname`).

## Existing Tool Considered
Syrupy 7.0.3 (in use) already exposes `update_snapshots` and `snapshot_dirname` on pytest's `Config`; no new tool is needed.
