# Tasks

## 1. Behavior

- [x] 1.1 Add failing tests in `tests/roadmap/phases/test_roadmap_phase_publish_branch.py`
  - Verification: `pytest -n 0 tests/roadmap/phases/test_roadmap_phase_publish_branch.py -q` failed with `ImportError` before implementation
- [x] 1.2 Add `HeadMovedError` and `publish_branch` in `src/devops_cli/roadmap/phases/publish.py`
  - Verification: `pytest -n 0 tests/roadmap/phases/test_roadmap_phase_publish_branch.py tests/roadmap/phases/test_roadmap_phase_publish.py -q`
- [x] 1.3 Update `src/devops_cli/roadmap/steps/fix_conflict_phases.py` to remove `write_patch` and use `publish_branch`
  - Verification: `pytest -n 0 tests/roadmap/steps/test_roadmap_step_fix_conflict.py -q`

## 2. Checks

- [x] 2.1 Run `ruff`, `mypy`, and archive OpenSpec change
  - Verification: `ruff check` and `mypy` pass and `devops openspec archive 11068-fix-conflict-branch-clone --yes` succeeds
