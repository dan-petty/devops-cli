# Design

## Decisions
- Record `update_snapshots` (bool) and `snapshot_dirname` (str) in `_tripwire_snapshot` inside `pytest_sessionstart` using `session.config.getoption(..., default=...)` so suites running with `-p no:syrupy` cleanly fall back to `(False, "__snapshots__")`.
- Filter out tracked diffs in `check_tracked_diff` only when `update_snapshots` is `True` and `Path(rel_path).parent.parts` contains the configured `snapshot_dirname` path components.
- Keep the check strictly limited to syrupy's plugin options without adding any `--snapshot-file-lock` flag or product-code path list.

## Rejected alternatives
- Reading `snapshot_update` via `config.getoption("snapshot_update")`: raises `ValueError` in Syrupy 7.0.3 because the destination name is `update_snapshots`.
- Adding `--snapshot-file-lock` or hardcoding file lists in product code: unsupported in Syrupy 7.0.3 and violates test-harness boundaries.
