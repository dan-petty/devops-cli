# Tasks

## 1. Behavior

- [x] 1.1 Verify `test_no_direct_comment_calls_outside_writer` fails on `origin/main` at `src/devops_cli/roadmap/steps/inherit.py:214` and add marker assertion in `tests/roadmap/steps/test_roadmap_step_inherit.py`.
  - Verification: `unset VIRTUAL_ENV && uv run pytest tests/invariants/test_architectural_invariants.py tests/roadmap/steps/test_roadmap_step_inherit.py -n 0`
- [x] 1.2 Add `CONST_ROADMAP_INHERIT_COMMENT_MARKER`, register `CommentJob.INHERIT` in `comment_registry.py`, and route `inherit.py` through `store.job_comment`.
  - Verification: `unset VIRTUAL_ENV && uv run pytest tests/invariants/test_architectural_invariants.py tests/roadmap/steps/test_roadmap_step_inherit.py tests/roadmap/stores/test_job_comment_writer.py tests/roadmap/stores/test_comment_repeat.py -n 0`

## 2. Documents

- [x] 2.1 Verify `uv run devops docs check` and `make lint`.
  - Verification: `unset VIRTUAL_ENV && uv run devops docs check && make lint`
