# Tasks

## 1. Behavior

- [x] 1.1 Update `COLLECT` and add a test for `--no-sync` / no `--frozen` without `uv.lock` in `tests/roadmap/implement/test_roadmap_implement_step_test_form.py`
  - Verification: `$ uv run devops ci test tests/roadmap/implement/test_roadmap_implement_step_test_form.py`
- [x] 1.2 Add `--no-sync` to `_form_failure` in `src/devops_cli/roadmap/implement/implement_step.py`
  - Verification: `$ uv run devops ci test tests/roadmap/implement/test_roadmap_implement_step_test_form.py`
