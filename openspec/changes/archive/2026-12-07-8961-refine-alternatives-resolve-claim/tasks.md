# Tasks

## 1. Behavior

- [x] 1.1 Write failing claim-selection tests for `refine`, `alternatives`, and `resolve`
  - Verification: `UV_COMPILE_BYTECODE=0 uv run devops test fail-to-pass --base origin/main`
- [x] 1.2 Enforce `claimed_by` in `refine`, `alternatives`, and `resolve` selection
  - Verification: `UV_COMPILE_BYTECODE=0 uv run pytest -n 4 tests/roadmap/refine/test_roadmap_refine_selection.py tests/roadmap/test_roadmap_alternatives.py tests/roadmap/test_roadmap_resolve.py -q`

## 2. Documents

- [x] 2.1 Update `claim` help text, regenerate command docs, and document claimed items in `docs/roadmap/refine.md`
  - Verification: `UV_COMPILE_BYTECODE=0 uv run devops docs check`
