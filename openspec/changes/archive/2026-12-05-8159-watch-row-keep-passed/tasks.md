# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests in `tests/roadmap/test_roadmap_watch_row.py` covering GraphQL and REST `keep_passed` behavior, failure-after-pass, and skipped-only runs.
  - Verification: `$ uv run pytest -n 0 -k "keep_passed or latest_contexts" tests/roadmap/test_roadmap_watch_row.py`
- [x] 1.2 Update `_latest_contexts`, `_parse_contexts`, and `_process_rest_pulls` in `src/devops_cli/roadmap/watch_row.py` to pass `keep_passed`.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_roadmap_watch_row.py`

## 2. Documents

- [x] 2.1 Update module docstring in `src/devops_cli/roadmap/watch_row.py` and verify documentation checks pass.
  - Verification: `$ uv run devops docs check`
