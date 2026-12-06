# Tasks

## 1. Behavior

- [x] 1.1 Update `tests/roadmap/test_roadmap_tools.py` to replace legacy stage fixture usages and assert the stage holder and 16 stage-only rows are removed
  - Verification: `$ uv run pytest -n 0 -q tests/roadmap/test_roadmap_tools.py`
- [x] 1.2 Remove stage holders, sets, 16 rows, exports, and stale docstring mentions from `src/devops_cli/roadmap/tools.py`
  - Verification: `$ uv run pytest -n 0 -q tests/roadmap && ! git grep -n -E 'HOLDER_STAGE|stage-extended|stage-research' -- src tests`

## 2. Documents

- [x] 2.1 Archive change and verify `openspec validate --all --strict`, `devops docs check`, and `make lint`
  - Verification: `$ uv run devops docs check && make lint`
