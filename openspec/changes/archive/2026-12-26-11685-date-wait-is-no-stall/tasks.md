# Tasks

## 1. The stall rule (behavior)

- [x] 1.1 Write `tests/roadmap/test_roadmap_stalled_date_wait.py`, and see the tests of the date wait fail
  - Verification: `$ uv run pytest -q -n 0 tests/roadmap/test_roadmap_stalled_date_wait.py`
- [x] 1.2 Add `date_wait_end`, use it in `is_stalled`, and give `due.py` the same function
  - Verification: `$ uv run pytest -q -n 3 tests/roadmap/test_roadmap_stalled_date_wait.py tests/roadmap/test_due_jobs.py tests/roadmap/test_roadmap_phase.py tests/roadmap/refine/test_roadmap_refine_wait_until.py`

## 2. The texts (documents)

- [x] 2.1 State the rule in the description of the metric, in the description of the alert and in the documents
  - Verification: `$ uv run pytest -q -n 3 tests/telemetry/test_telemetry_instruments.py tests/prometheus`
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the release runs in the cluster, compare `uv run devops roadmap inbox --kind stalled` of a repository that has an item with `refine.next_step` = `date` with its open items, and post in one comment on #11685 that the list holds no such item before its date.
