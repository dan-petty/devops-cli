# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests in `tests/roadmap/test_roadmap_failure.py` (`check-name-fail-to-pass`) and `tests/roadmap/steps/test_roadmap_due_steps.py` (`test_the_fix_unit_takes_a_failed_fail_to_pass_check`).
  - Verification: `UV_COMPILE_BYTECODE=0 uv run pytest tests/roadmap/test_roadmap_failure.py tests/roadmap/steps/test_roadmap_due_steps.py -q`
- [x] 1.2 Add `re.escape(CONST_FAIL_TO_PASS_CHECK_NAME)` to `_CHECK_NAMES` `FailureClass.TEST` rule in `src/devops_cli/roadmap/failure.py`.
  - Verification: `UV_COMPILE_BYTECODE=0 uv run python -c "from devops_cli.roadmap.failure import classify_failure, FailureEvidence; print(classify_failure(FailureEvidence(check='Fail-to-Pass Check')))" && UV_COMPILE_BYTECODE=0 uv run pytest tests/roadmap/test_roadmap_failure.py tests/roadmap/steps/test_roadmap_due_steps.py -q`

## 2. Documents

- [x] 2.1 Add the `Fail-to-Pass Check` scenario to `openspec/specs/roadmap-failure-taxonomy/spec.md` and pass `make lint`.
  - Verification: `grep -n "Fail-to-Pass Check" openspec/specs/roadmap-failure-taxonomy/spec.md && UV_COMPILE_BYTECODE=0 make lint`
