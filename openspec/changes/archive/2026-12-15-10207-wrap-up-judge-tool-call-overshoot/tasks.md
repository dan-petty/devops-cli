# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for parallel `tool_calls_limit` wrap-up and `refine_judge` stop classification
  - Verification: `$ uv run pytest -n 4 tests/roadmap/refine/test_roadmap_refine_investigation.py tests/roadmap/refine/test_roadmap_refine_judge_limits.py tests/roadmap/test_roadmap_failure.py`
- [x] 1.2 Add tool-less wrap-up on parallel `tool_calls_limit` overshoot in `investigate()`
  - Verification: `$ uv run pytest -n 4 tests/roadmap/refine/test_roadmap_refine_investigation.py`
- [x] 1.3 Add `AgentLimitReachedError`, map `FailureClass.LIMIT_REACHED`, log `refine_judge` error result lines, and record `refine.failed_step="judge"`
  - Verification: `$ uv run pytest -n 4 tests/roadmap/refine/test_roadmap_refine_judge_limits.py tests/roadmap/refine/test_roadmap_refine_failure_class.py tests/roadmap/test_roadmap_failure.py`

## 2. Documents

- [x] 2.1 Update `docs/roadmap/refine.md`, regenerate `docs/ERRORS.md`, and archive the OpenSpec change
  - Verification: `$ uv run devops docs check && uv run devops openspec validate --all --strict`
