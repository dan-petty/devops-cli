# Tasks

## 1. Behavior

Kind: behavior.

- [x] 1.1 Write failing tests in `tests/roadmap/steps/test_roadmap_step_cleanup.py` covering a branch deleted from `origin` mid-round (skip and log `cleanup_round`) and a fetch failure for a branch that `origin` still holds (fails the round)
  - Verification: `$ uv run pytest tests/roadmap/steps/test_roadmap_step_cleanup.py -q`
- [x] 1.2 Add `remote_head_exists` in `src/devops_cli/roadmap/clone_git.py` and handle vanished remote refs in `_app_only` of `src/devops_cli/roadmap/steps/cleanup.py`
  - Verification: `$ uv run pytest tests/roadmap/steps/test_roadmap_step_cleanup.py -q`

## 2. Documents

Kind: other.

- [x] 2.1 Validate OpenSpec and `uv run devops docs check`
  - Verification: `$ uv run devops docs check`
