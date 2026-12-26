# Tasks

## 1. The count before the row is judged (code)

- [x] 1.1 Add tests to `tests/roadmap/test_roadmap_run_row_cadence.py`: an item after an empty round, no item to take (each item checked, in the retry delay or in progress), the check off, a recorded backlog, the reads of a round that is not due, and a lane with no such row. See the first one fail
  - Verification: `$ uv run pytest -n 0 --no-cov tests/roadmap/test_roadmap_run_row_cadence.py`
- [x] 1.2 Add `takeable_unchecked` to `src/devops_cli/roadmap/alternatives.py` and `_Cadences.with_unchecked` to `src/devops_cli/roadmap/run.py`, and share one read of the open items with `_urgent_batch`
  - Verification: `$ uv run pytest -n 2 --no-cov tests/roadmap/test_roadmap_run_row_cadence.py tests/roadmap/test_roadmap_urgent_wake.py tests/roadmap/test_roadmap_run_due_table.py`

## 2. Documents (docs)

- [x] 2.1 State the rule in `docs/CLUSTER.md`, `docs/roadmap/alternatives.md`, the description of `backlog_threshold` the help of `devops roadmap run`, the log line of the queue and the description of `devops_cli_roadmap_row_interval_seconds`
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- 7 days after the release, measure the time from the filing of each new P2 and P3 item to its first check, as the table of #11697 does, and post the median, the 90th percentile and the count above 60 minutes on #11697.
