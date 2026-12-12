# Tasks

## 1. Behavior

- [x] 1.1 Write a failing test: a blocked state read keeps `/healthz` at 200 and the rows wait
  - Verification: `$ uv run pytest tests/server/test_service_rows_lease.py -k blocks_keeps_the_probes`
- [x] 1.2 Run the state read in a worker thread in `_hold_rows`
  - Verification: `$ uv run pytest tests/server`

## 2. Documents

- [x] 2.1 Add the scenario to the requirement of the capability
  - Verification: `$ uv run devops openspec validate 9422-retire-lane-state-off-the-event-loop --strict`
