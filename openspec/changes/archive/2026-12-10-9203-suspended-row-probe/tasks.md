# Tasks

## 1. Behavior

- [x] 1.1 Write the failing test for a row with no due rule
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_ledger_retry_after.py -k one_probe_round`
- [x] 1.2 Remove the hour from the input of a round
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_ledger_retry_after.py tests/roadmap/test_roadmap_run_failure_ledger.py`

## 2. Documents

- [x] 2.1 Update the text that names the hour rule
  - Verification: `$ uv run devops docs check`
