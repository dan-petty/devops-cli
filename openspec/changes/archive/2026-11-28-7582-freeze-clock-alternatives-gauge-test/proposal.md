# Proposal: #7582

## Why

`test_the_row_sends_the_gauges_for_a_round_with_every_check_current` (`tests/roadmap/test_roadmap_alternatives.py:3778`) fails on `main` starting `2026-11-28` because `_mark_checked(..., days=0)` stamps `checked_at` to `NOW` (`2026-10-29T12:00:00Z`), which crosses the 30-day recheck threshold against live wall-clock time.

## What Changes

- Freeze wall-clock time at `NOW` with `@time_machine.travel(NOW, tick=False)` on `test_the_row_sends_both_gauges_for_a_round_that_checks_items` and `test_the_row_sends_the_gauges_for_a_round_with_every_check_current` in `tests/roadmap/test_roadmap_alternatives.py`.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

None.

## Impact

- Tests: `tests/roadmap/test_roadmap_alternatives.py`

## Feasibility

Reproduced locally on `origin/main` (`test_the_row_sends_the_gauges_for_a_round_with_every_check_current` failed while `197` siblings passed) and in CI Quality Gate shard 3. `time_machine` is already imported and used in the same test module.

## Existing Tool Considered

Reuses the existing `time_machine.travel` decorator already imported at the top of `tests/roadmap/test_roadmap_alternatives.py` (#7582).
