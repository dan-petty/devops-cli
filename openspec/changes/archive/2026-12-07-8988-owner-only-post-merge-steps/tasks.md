# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for `post_merge_step_kind`, `owner_class_of`, `refine`, and `resolve_answer` (#8988)
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest -q tests/roadmap/refine/test_roadmap_refine_person_wait.py tests/roadmap/test_roadmap_resolve_answer.py tests/roadmap/test_roadmap_resolve.py`
- [x] 1.2 Extract `src/devops_cli/roadmap/owner_steps.py`, check `owner_class_of` in `post_merge_step_kind`, update callers, and remove `_is_post_merge_person_question`
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest -q tests/roadmap/refine/test_roadmap_refine_person_wait.py tests/roadmap/test_roadmap_resolve_answer.py tests/roadmap/test_roadmap_resolve.py`

## 2. Documents

- [x] 2.1 Add OpenSpec delta scenario in `specs/roadmap-refine/waits/spec.md` and validate OpenSpec
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pre-commit run openspec-validate --all-files`
