# Tasks

## 1. Name refine on a changed resolve answer

Kind: behavior. Reads: `src/devops_cli/roadmap/refine/refine_resolve.py`. Changes: `tests/roadmap/test_due_jobs.py`, `src/devops_cli/roadmap/due.py`.

- [x] 1.1 Tests for a Ready and a judged item with a changed answer, equal hashes, no answer, a closed item, a person cause and an unchanged record fail first.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_due_jobs.py -q`
- [x] 1.2 `due_jobs` adds `Job.REFINE` when `resolve_answers_changed` is true in the four phases.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_due_jobs.py -q`

## 2. Documents

- [x] 2.1 The spec of `roadmap-due-jobs` and the refine row of `docs/ROADMAP_WORKFLOW.md` name the rule.
  - Verification: `$ uv run devops docs check`
