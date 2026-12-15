# Tasks

## 1. Behavior

- [x] 1.1 Filter internal identifiers from `rule_queries` and boilerplate/test/template hits in `hit_gate` (#10025)
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest -n 4 tests/roadmap/references/test_reference_queries.py tests/roadmap/references/test_reference_step.py`
- [x] 1.2 Slice permalinks on executable code lines, pass `snippet` to `brain.reference_relevance`, and filter in `on` mode (#10025)
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest -n 4 tests/roadmap/references/ tests/roadmap/test_roadmap_alternatives_references.py`

## 2. Documents

- [x] 2.1 Verify generated documentation and OpenSpec specs
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run devops docs check`
