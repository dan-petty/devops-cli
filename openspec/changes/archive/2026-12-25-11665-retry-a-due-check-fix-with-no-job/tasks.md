# Tasks

## 1. A due check fix with no Job starts in the next round

Kind: behavior. Changes: `src/devops_cli/roadmap/watch_row.py`, `src/devops_cli/roadmap/fix_checks_row.py`, `tests/roadmap/test_roadmap_sweep_sigterm.py`, `tests/roadmap/test_roadmap_fix_checks_row.py`.

- [x] 1.1 Write the tests for a refused start and a stop signal at the first and the second start, and for the pull requests that a round settles
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_sweep_sigterm.py tests/roadmap/test_roadmap_fix_checks_row.py`
- [x] 1.2 Name the settled pull requests in `run_fix_checks_round`, and remove the backoff of the others in `watch_round`
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_sweep_sigterm.py tests/roadmap/test_roadmap_fix_checks_row.py tests/roadmap/test_roadmap_watch_row.py`

## 2. The cluster document

Kind: documents. Changes: `docs/CLUSTER.md`.

- [x] 2.1 Say in the fix-checks paragraph what the next round does after a stopped round
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
