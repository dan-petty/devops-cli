# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests (Hypothesis state-transition property test, skip conditions, refine outside-hash preservation, one Staged path, explain output, and workflow table coverage)
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_due_jobs.py`
- [x] 1.2 Implement `src/devops_cli/roadmap/due.py` and integrate into `src/devops_cli/roadmap/explain.py`
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_due_jobs.py`

## 2. Documents and Checks

- [x] 2.1 Add the pipeline table to `docs/ROADMAP_WORKFLOW.md` and pass `make lint` and `devops docs check`
  - Verification: `$ make lint`
