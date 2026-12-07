# Proposal: #9009

## Why
`tests/roadmap/test_roadmap_ask_tools.py` and `tests/roadmap/test_roadmap_research_measure.py` store `ResearchIndex` records timestamped `2026-11-07T12:00:00Z` with a 30-day default TTL without pinning the wall clock. Once `2026-12-07T12:00:00Z` passed, `ResearchAsk.lookup()` read `datetime.now(UTC)` and saw those records as expired, triggering unmocked `web_search` / `html.duckduckgo.com` calls and breaking CI across PRs.

## What Changes
- Freeze time at `_NOW = datetime(2026, 11, 7, 12, 0, tzinfo=UTC)` in `tests/roadmap/test_roadmap_ask_tools.py` and `tests/roadmap/test_roadmap_research_measure.py` via `@time_machine.travel(_NOW, tick=False)`.
- Sets `skip_specs: true` because only test files are updated and no observable product behavior changes.

## Capabilities
None (`skip_specs: true`). Updates test clock determinism only.

## Impact
Restores deterministic execution of `tests/roadmap/test_roadmap_ask_tools.py` and `tests/roadmap/test_roadmap_research_measure.py` regardless of wall-clock date.

## Feasibility
Confirmed by reproducing the exact failure locally (`2 failed, 1 error`) and matching the existing `@time_machine.travel` pattern used in `tests/roadmap/test_roadmap_page_fetch.py`.

## Existing Tool Considered
Uses already-installed `time-machine` (`@time_machine.travel`), adding zero new dependencies.
