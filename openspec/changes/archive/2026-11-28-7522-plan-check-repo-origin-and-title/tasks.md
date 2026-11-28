# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for cross-repo fetch, base revision isolation, and reusable title checks in `tests/roadmap/test_roadmap_plan_check.py` and `tests/commands/test_roadmap_plan_check_cmd.py`.
  - Kind: behavior.
  - Verification: `$ uv run devops ci test tests/commands/test_roadmap_plan_check_cmd.py tests/roadmap/test_roadmap_plan_check.py`
- [x] 1.2 Implement `_fetch_remote`, update `_base_revision`, and extract `_find_title_check` in `src/devops_cli/roadmap/plan_check.py`.
  - Kind: behavior.
  - Verification: `$ uv run devops ci test tests/commands/test_roadmap_plan_check_cmd.py tests/roadmap/test_roadmap_plan_check.py`

## 2. Documents

- [x] 2.1 Update the `roadmap-plan-check` capability spec delta and verify OpenSpec checks pass.
  - Kind: other.
  - Verification: `$ uv run devops openspec check`

Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
