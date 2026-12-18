# Tasks

## 1. Behavior

- [x] 1.1 Write the failing tests: a fake store with one stalled, one parked and one fresh item lists only the stalled item; `--kind stalled` reads the lines
  - Verification: `$ uv run pytest -n 4 tests/github/test_github_metrics.py tests/roadmap/test_roadmap_inbox_stalled.py`
- [x] 1.2 Share the check between the metric and the list, add the class `stalled`, and read it for `--kind stalled`
  - Verification: `$ uv run pytest -n 4 tests/github/test_github_metrics.py tests/github/test_github_metrics.py tests/roadmap/test_roadmap_inbox_stalled.py tests/roadmap/test_roadmap_inbox.py`

## 2. Documents

- [x] 2.1 Name the command in the alert description, `docs/CLUSTER.md` and `docs/roadmap/inbox.md`, and regenerate `docs/CLI_REFERENCE.md`
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
