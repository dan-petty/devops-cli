# Tasks

## 1. A due check fix whose head is not known starts in the next round

Kind: behavior. Changes: `src/devops_cli/roadmap/fix_checks_row.py`, `src/devops_cli/roadmap/watch_row.py`, `tests/roadmap/test_roadmap_sweep_sigterm.py`, `tests/roadmap/test_roadmap_fix_checks_row.py`.

- [x] 1.1 Write the test of two rounds for a head read that fails, a closed pull request and a moved head
  - Verification: `$ uv run pytest -n 3 tests/roadmap/test_roadmap_sweep_sigterm.py`
- [x] 1.2 Leave a pull request with a failed head read out of `settled`, and remove the backoff of each unsettled pull request after each round
  - Verification: `$ uv run pytest -n 3 tests/roadmap/test_roadmap_sweep_sigterm.py tests/roadmap/test_roadmap_fix_checks_row.py tests/roadmap/test_roadmap_watch_row.py`

## 2. The cluster document

Kind: documents. Changes: `docs/CLUSTER.md`.

- [x] 2.1 Name the failed head read in the fix-checks paragraph
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
