# Tasks

## 1. Behavior

- [x] 1.1 Write failing TDD tests for unknown path checks, person Ready review, `cannot_build` path and review checks, tool-backed `refine_judge`, and ADR index passing
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest -n 0 -q tests/roadmap/refine/test_roadmap_refine_fact_checks.py` (`7 failed` on base)
- [x] 1.2 Add `missing_paths_in_text` and `missing_paths_in_entries` in `src/devops_cli/docs/path_collector.py` and wire `unknown_path` into `form_checks` and `_handle_cannot_build`
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest -n 0 -q tests/roadmap/refine/test_roadmap_refine_fact_checks.py` (`7 passed`)
- [x] 1.3 Run `refine_judge` with `search_code`/`read_file` tools and ADR index, extend review to human-authored Ready items and `cannot_build` replies, and bump `CONST_ROADMAP_REFINE_RULES_SINCE`
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest -q tests/roadmap tests/invariants`

## 2. Documents

- [x] 2.1 Update `src/devops_cli/ai/tasks/roadmap_refine_proposal.md` and `docs/roadmap/refine.md`
  - Verification: `$ UV_COMPILE_BYTECODE=0 make lint`
