# Tasks

## 1. Behavior

- [x] 1.1 Write failing trace-propagation test under an active `asyncio.run` loop, plus no-loop regression, concurrency `Barrier(2)` bound test, and job-order exception collection test in `tests/review/test_review_group_analysis.py`
  - Verification: `$ uv run pytest tests/review/test_review_group_analysis.py -q`
- [x] 1.2 Replace `ReviewWorkerPool` in `src/devops_cli/review/analysis.py` with `ContextPropagatingThreadPoolExecutor`, delete `src/devops_cli/ai/review/pool.py`, `ReviewPoolError`, pool exports, and the three pool constants
  - Verification: `$ uv run pytest tests/review/test_review_group_analysis.py tests/telemetry tests/ai/review -q`
- [x] 1.3 Delete `tests/ai/review/test_ai_review_pool.py` and the removed-limiter test in `tests/ai/review/test_pre_analysis_scope.py`
  - Verification: `$ uv run pytest tests/ai/review -q`

## 2. Documents

- [x] 2.1 Update `parallel` help strings in `src/devops_cli/lang/en/help.py`, update MCP snapshot, run `devops docs generate`, validate OpenSpec, and run `make lint`
  - Verification: `$ uv run pytest tests/ai/mcp/test_mcp_tool_listing.py -q && make lint`
