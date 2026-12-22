# Tasks

## 1. Behavior

- [x] 1.1 Update `Publisher` signature in `src/devops_cli/roadmap/steps/fix_checks.py`
  - Verification: `mypy src/devops_cli/roadmap/steps/fix_checks.py src/devops_cli/roadmap/steps/fix_checks_phases.py`
- [x] 1.2 Remove `write_patch`/`read_output` and wire `publish_branch` in `src/devops_cli/roadmap/steps/fix_checks_phases.py`
  - Verification: `pytest -n 0 tests/roadmap/steps/test_roadmap_step_fix_checks.py tests/roadmap/steps/test_roadmap_step_fix_checks_repair.py tests/github/test_github_app_identity.py -q`

## 2. Checks

- [x] 2.1 Run `ruff`, `mypy`, and archive OpenSpec change
  - Verification: `ruff check`, `mypy`, and `devops openspec archive 11065-fix-checks-branch-clone --yes` succeed
