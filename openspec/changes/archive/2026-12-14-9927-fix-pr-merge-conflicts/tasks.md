# Tasks

## 1. Conflict routing and fix-conflict admission (behavior)

- [x] 1.1 Add failing tests covering trusted person, claimed, and non-roadmap conflict Jobs without comments, watch-ledger persistence, and refusal of forks, untrusted authors, non-default base branches, and stopped items.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_watch_fix_conflict.py tests/roadmap/steps/test_roadmap_step_fix_conflict.py`
- [x] 1.2 Remove `COMMENT_CONFLICT` from `watch.py`, `due.py`, and `watch_row.py`; add trust and fork fields to `PullStatus` and `WatchState`; route all trusted same-repo conflicts (including non-roadmap PRs) to `fix-conflict`; update `fix_conflict.py` and `fix_conflict_phases.py` admission and `authors=False` clone; update affected unit tests.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_due_steps.py tests/roadmap/steps/test_roadmap_step_fix_conflict.py tests/roadmap/test_roadmap_watch_fix_conflict.py tests/roadmap/test_roadmap_watch_row.py tests/roadmap/test_due_jobs.py tests/github/ tests/invariants/`

## 2. Documents and manifests (docs)

- [x] 2.1 Update settings/help descriptions, ConfigMap comments, workflow docs, and regenerate generated docs with `devops docs generate`.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
