# Tasks

## 1. The two lines

Kind: other. Changes: `src/devops_cli/roadmap/run.py`, `src/devops_cli/roadmap/stage/stage.py`, `src/devops_cli/roadmap/stage/stage_left_out.py`, `src/devops_cli/config/settings.py`, `src/devops_cli/lang/en/messages.py`, `tests/telemetry/test_roadmap_row_cadence_gauges.py`, `tests/roadmap/stage/test_roadmap_stage_job.py`, `tests/conftest.py`.

- [x] 1.1 Remove the two lines, their messages and the process memory. The tests of the gauges and of the label `reason` keep each value.
  - Verification: `$ uv run pytest -n 0 tests/telemetry/test_roadmap_row_cadence_gauges.py tests/roadmap/stage/test_roadmap_stage_job.py`
  - Verification: `$ ! git grep -nE 'log_left_out|run_row_queue|stage left out' -- src tests docs`

## 2. The document

Kind: other. Changes: `docs/CLUSTER.md`.

- [x] 2.1 Name the gauges in item 23, and the label `reason` and `devops roadmap explain` in item 15.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the release that holds the change, read the two gauges of one row and the reason of one left-out item with `devops roadmap explain`, and post both in one comment on #11849.
