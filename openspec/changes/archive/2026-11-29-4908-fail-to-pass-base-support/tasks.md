# Tasks

## 1. Behavior

- [x] 1.1 Add failing offline tests in `tests/ci/test_fail_to_pass.py` for restoring changed support files and `tests/conftest.py` to base, keeping head test/check/new-support modules, leaving deleted support files at base, dry-run listing base support reads, and reporting uncollectable changed tests as errored on base
  - Verification: `$ uv run pytest --cov-fail-under=0 tests/ci/test_fail_to_pass.py`
- [x] 1.2 Implement `is_support_file`, `ChangedTests.support_files`, base support-file restoration in `materialise_base_with_head_tests`, and dry-run steps in `plan_fail_to_pass` (`src/devops_cli/ci/fail_to_pass.py`)
  - Verification: `$ uv run pytest --cov-fail-under=0 tests/ci/test_fail_to_pass.py`

## 2. Documents

- [x] 2.1 Update `CONTRIBUTING.md` (`Fail-to-Pass Evidence`) with the base support-file replay rule and new-helper placement guidance, and verify `uv run devops docs check` and `uv run devops ci --check --only lint,format,typecheck,docs,openspec`
  - Verification: `$ uv run devops docs check && uv run devops ci --check --only lint,format,typecheck,docs,openspec`
