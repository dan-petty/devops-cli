# Tasks

## 1. behavior: a quoted text is no path

- [x] 1.1 Add the case `test-path-inside-a-quoted-text` to the accepted samples in `tests/roadmap/stage/test_roadmap_stage_plan_checks.py`, and see it fail with the old rule. Add the case `redirect-inside-a-quoted-text`. Add five refused cases: a path under `tests/` after an option, in quotes, after a redirect, after an open quote, and between two quoted redirect signs.
  Verification: `uv run pytest -n 3 tests/roadmap/stage/test_roadmap_stage_plan_checks.py`
- [x] 1.2 Read the words of the command in `src/devops_cli/roadmap/stage/stage_plan_checks.py`, and refuse the command only for a word that is a path under `tests/`.
  Verification: `uv run pytest -n 3 tests/roadmap/stage/test_roadmap_stage_plan_checks.py`
