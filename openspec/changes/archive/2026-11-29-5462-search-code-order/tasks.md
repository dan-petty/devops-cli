# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for archive exclusion, optional `path`, code-first ordering, 200-character line cut, top-directory left-out counts, and tool descriptions
  - Verification: `$ uv run pytest tests/roadmap/refine/test_roadmap_refine_investigation.py tests/roadmap/stage/test_roadmap_stage_tools.py -k search_code`
- [x] 1.2 Implement shared `search_code` filtering, ordering, per-line cut, left-out counts, and updated docstring in `src/devops_cli/roadmap/refine/refine_investigation.py`
  - Verification: `$ uv run pytest tests/roadmap/refine/test_roadmap_refine_investigation.py tests/roadmap/stage/test_roadmap_stage_tools.py`

## 2. Documents

- [x] 2.1 Update `src/devops_cli/ai/tasks/roadmap_stage_tools.md` to describe the `search_code` behavior and run CI checks
  - Verification: `$ uv run devops ci --check --no-cache --only lint,format,typecheck,docs,openspec,test-tree`
