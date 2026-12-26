# Tasks

## 1. The metrics row counts the inbox with fewer reads

Kind: behavior. Changes: `src/devops_cli/roadmap/inbox.py`, `src/devops_cli/roadmap/pull_labels.py`, `src/devops_cli/roadmap/run.py`, `src/devops_cli/config/constants.py`, `tests/commands/test_roadmap_metrics_traffic_hold.py`.

- [x] 1.1 Write the test of a round with an updated clone, an old one, one whose fetch failed, one that was never fetched and one with no labels file
  - Verification: `$ uv run pytest -n 3 tests/commands/test_roadmap_metrics_traffic_hold.py`
- [x] 1.2 Read only the counted kinds, and the labels file from the updated clone
  - Verification: `$ uv run pytest -n 3 tests/commands/test_roadmap_metrics_traffic_hold.py tests/roadmap/test_roadmap_run_metrics.py tests/roadmap/test_roadmap_inbox.py`

## 2. The inbox document

Kind: documents. Changes: `docs/roadmap/inbox.md`.

- [x] 2.1 Say which reads the metrics row does not send
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
- After the release: measure the requests of the job `roadmap-metrics` with the status `none` for each repository over 3 hours.
