# Tasks

## 1. Behavior

- [x] 1.1 Update tests in `tests/roadmap/steps/test_roadmap_step_fix_conflict.py` to expect `model` for non-rule conflicts and default-branch resolution for OpenSpec archive conflicts
  - Verification: `UV_COMPILE_BYTECODE=0 uv run devops test fail-to-pass --base origin/main`
- [x] 1.2 Export `is_rule_path` from `rebase.py`, delete `_settles`, and update `plan_reason`
  - Verification: `UV_COMPILE_BYTECODE=0 uv run pytest tests/roadmap/steps/test_roadmap_step_fix_conflict.py tests/roadmap/phases/test_roadmap_phase_rebase.py -q`

## 2. Documents

- [x] 2.1 Update docstrings, CLI help, `tier1_mode` description, regenerated docs, and `roadmap-fix-conflict` spec
  - Verification: `UV_COMPILE_BYTECODE=0 uv run devops docs check`
