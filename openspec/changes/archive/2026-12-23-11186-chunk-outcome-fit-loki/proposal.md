# Proposal: #11186

## Why
`outcome-fit` reads 28 days of decision records from Loki in one request using `{namespace="devops"} |= "decision "`. `execute_loki_query` hardcodes `timeout=10.0`. Against live homelab Loki on 2026-12-23, 1 day took 3.14 s, 7 days took 12.09 s, and 28 days timed out past 25 s, causing `outcome-fit-manual-1223` to fail with `httpx2.ReadTimeout` (#4843).

## What Changes
- Add an optional `timeout: float = 10.0` keyword argument to `execute_loki_query` and `read_loki_window` in `src/devops_cli/k8s/logql.py` (keeping the default unchanged for existing callers).
- Slice `_read_decision_records` in `src/devops_cli/roadmap/steps/outcome_fit.py` into 1-day windows with `timeout=30.0` and deduplicate `(timestamp, line)` across slice boundaries.
- Add `test_read_decision_records_chunks_by_day_with_longer_timeout` and update the fake `read_loki_window` in `tests/roadmap/test_roadmap_outcome_fit.py` to filter by `[start, end)`.

## Capabilities
- `roadmap-outcome-monitoring`: read the 28-day decision window from Loki in bounded daily slices without hitting the 10 s default timeout.

## Impact
`outcome-fit` reads each day in ~3 s instead of timing out on a single 28-day query. Existing `execute_loki_query` and `read_loki_window` callers keep their 10 s default timeout.

## Feasibility
Verified against live `svc/loki:3100` in namespace `logging` on 2026-12-23 (1 d: 3.14 s, 7 d: 12.09 s, 28 d: timed out >25 s) and `tests/roadmap/test_roadmap_outcome_fit.py` (26 passed with `test_logql_metrics.py`).

## Existing Tool Considered
Reuses the existing `read_loki_window` helper in `src/devops_cli/k8s/logql.py` and matches the daily loop in `fetch_daily_snapshots`.
