# Tasks

## 1. Behavior

- [x] 1.1 Write failing unit tests covering `resolve_data_path` self-ignoring `.data/.gitignore`, preserving existing `.data/.gitignore`, skipping absolute/user roots, and implement/fix-checks scratch `.data/.gitignore`.
  - Verification: `UV_COMPILE_BYTECODE=0 uv run pytest -q tests/core/test_core_repo.py tests/core/test_data_dir_worktrees.py tests/roadmap/implement/test_roadmap_implement_phases.py tests/roadmap/steps/test_roadmap_step_fix_checks_repair.py tests/security/test_osv_scanner.py tests/config/test_setting_overrides_reach_their_readers.py`
- [x] 1.2 Implement `ensure_data_gitignore`, update `resolve_data_path`, implement/fix-checks scratch creation, and lazy `OsvScanner.snapshot_digest`.
  - Verification: `UV_COMPILE_BYTECODE=0 uv run pytest -q tests/core/test_core_repo.py tests/core/test_data_dir_worktrees.py tests/roadmap/implement/test_roadmap_implement_phases.py tests/roadmap/steps/test_roadmap_step_fix_checks_repair.py tests/security/test_osv_scanner.py tests/config/test_setting_overrides_reach_their_readers.py`

## 2. Documents

- [x] 2.1 Update `DataConfig.dir` description, docs generator prose, and regenerate `docs/CONFIGURATION.md`.
  - Verification: `UV_COMPILE_BYTECODE=0 uv run devops docs check && grep -n "\.data/\.gitignore" docs/CONFIGURATION.md`
