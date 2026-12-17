# Tasks

## 1. Behavior

- [x] 1.1 Add the failing test of a limit that states no job to `tests/roadmap/stage/test_roadmap_stage_time.py`, then ask for the word "job" in `_JOB_TIME_LIMIT`.
  - Verification: `$ uv run pytest tests/roadmap/stage/test_roadmap_stage_time.py` passes. The 3 new cases fail on `main`.

## 2. Documents

- [x] 2.1 State the rule in `docs/ROADMAP_WORKFLOW.md`.
  - Verification: `$ uv run devops docs check` exits 0.
