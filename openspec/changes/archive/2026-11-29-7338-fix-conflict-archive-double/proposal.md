# Proposal: #7338

## Why

The `archive` test double in `tests/roadmap/steps/test_roadmap_step_fix_conflict.py` moves an active change folder into a fixed archive destination without removing any prior directory there, which raises `OSError: [Errno 39] Directory not empty` when archived twice in the same clone.

## What Changes

- Remove an existing archive destination before moving the active change folder in the `tests/roadmap/steps/test_roadmap_step_fix_conflict.py` archive test double (`_archive_change`).
- Add a unit test verifying that calling `_archive_change` twice with an existing archive destination succeeds cleanly and preserves `tasks.md`.

## Capabilities

- None (`test` only; fixes test double idempotency).

## Impact

- `tests/roadmap/steps/test_roadmap_step_fix_conflict.py`

## Feasibility

Verified `repair_round` already isolates each round with `tempfile.TemporaryDirectory(prefix="devops-fix-conflict-")` in `src/devops_cli/roadmap/steps/fix_conflict_phases.py`, and identified `archive(cwd)` in `tests/roadmap/steps/test_roadmap_step_fix_conflict.py` as the conflicting fixed-destination move.

## Existing Tool Considered

Uses `shutil` and pytest/pytest-xdist already present in the repository; no new tool required.
