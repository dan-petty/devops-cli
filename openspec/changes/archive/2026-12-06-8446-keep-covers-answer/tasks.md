# Tasks

## 1. Behavior

- [x] 1.1 Write failing unit tests in `tests/roadmap/refine/test_roadmap_refine_covers_check.py` for same-tool preservation, tool-change discard, bot/job/`actor` exclusion, and `CoversQuestion` docstring rule
  - Verification: `$ uv run pytest -n 0 -q tests/roadmap/refine/test_roadmap_refine_covers_check.py`
- [x] 1.2 Update `covers_question` and `CoversQuestion` in `src/devops_cli/roadmap/refine/refine.py`
  - Verification: `$ uv run pytest -n 0 -q tests/roadmap/refine/test_roadmap_refine_covers_check.py`

## 2. Documents & Checks

- [x] 2.1 Update `docs/roadmap/alternatives.md` with the same-tool reply rule
  - Verification: `$ uv run devops docs check`
- [x] 2.2 Run tests, archive OpenSpec change, and pass `make lint`
  - Verification: `$ uv run pytest -n 0 -q tests/roadmap/refine/ tests/roadmap/test_roadmap_alternatives.py && uv run devops openspec archive 8446-keep-covers-answer && make lint`
