# Design

## Decisions
- Apply `@time_machine.travel(_NOW, tick=False)` at `_NOW = datetime(2026, 11, 7, 12, 0, tzinfo=UTC)` to all clock-dependent tests in `tests/roadmap/test_roadmap_ask_tools.py` and `tests/roadmap/test_roadmap_research_measure.py` so `Record.is_fresh()` evaluates freshness relative to the same frozen clock used when populating `ResearchIndex`.

## Rejected alternatives
- Advancing the hardcoded literal date by 30 days (repeats the time-bomb failure a month later).
- Adding a clock parameter to `ResearchIndex` solely for these tests when `time-machine` is already the test-suite standard.
