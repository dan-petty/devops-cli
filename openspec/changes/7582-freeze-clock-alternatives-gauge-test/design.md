# Design

## Decisions

1. **Freeze wall clock with `@time_machine.travel(NOW, tick=False)` on both `_mark_checked` row-gauge tests:** Matches existing frozen-clock tests in `tests/roadmap/test_roadmap_alternatives.py` (such as line 600) so `checked_at` ages stay relative to `NOW` regardless of calendar date.

## Rejected alternatives

- **Advance `NOW` or stamp relative to `datetime.now(UTC)`:** Ties tests to live wall-clock execution rather than deterministic time, risking flaky boundary behavior at midnight or DST transitions.
