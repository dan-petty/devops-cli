# Proposal: #8513

## Why
`src/devops_cli/ai/review/pool.py` runs synchronous, blocking group analysis jobs inside `asyncio.run` and `asyncio.to_thread` with a `TokenBucketRateLimiter` (`DEFAULT_REVIEW_RATE_LIMIT`, `DEFAULT_REVIEW_RATE_CAPACITY`). When the caller already runs an event loop, `ReviewWorkerPool.run_sync` starts `asyncio.run` inside a plain `concurrent.futures.ThreadPoolExecutor` thread, which clears `ContextVar` trace state and splits `ai.llm.chat` spans into new trace roots. The plain `ThreadPoolExecutor` is also banned under Ruff `TID251` (`#8504`).

## What Changes
- Replace `ReviewWorkerPool` in `src/devops_cli/review/analysis.py` `run_group_analysis` with `ContextPropagatingThreadPoolExecutor` from `devops_cli.telemetry`, submitting `functools.partial(_execute_single_group_job, ...)` and collecting outcomes in job order (preserving exceptions for `_process_group_job_outcomes`) with `pool.shutdown(wait=True, cancel_futures=True)` in `finally`.
- Delete `src/devops_cli/ai/review/pool.py`, `ReviewPoolError` from `src/devops_cli/exceptions/ai.py`, pool exports from `src/devops_cli/ai/review/__init__.py`, and constants `DEFAULT_REVIEW_CONCURRENCY`, `DEFAULT_REVIEW_RATE_LIMIT`, and `DEFAULT_REVIEW_RATE_CAPACITY` from `src/devops_cli/config/defaults.py`.
- Remove `tests/ai/review/test_ai_review_pool.py` and `test_pre_analysis_does_not_wait_for_the_model_call_rate_limit` from `tests/ai/review/test_pre_analysis_scope.py`.
- Update `OptionHelp.parallel` and `ReviewCommandHelp.parallel` in `src/devops_cli/lang/en/help.py`, update `tests/ai/mcp/__snapshots__/test_mcp_tool_listing/test_the_tool_listing_matches_the_snapshot.json`, and regenerate docs via `devops docs generate`.

## Capabilities
### New Capabilities
- `review-group-thread-pool`: Context-propagating bounded thread pool execution for review group analysis.

## Impact
- `src/devops_cli/review/analysis.py`, `src/devops_cli/ai/review/__init__.py`, `src/devops_cli/exceptions/ai.py`, `src/devops_cli/config/defaults.py`, `src/devops_cli/lang/en/help.py`
- `src/devops_cli/ai/review/pool.py` (deleted), `tests/ai/review/test_ai_review_pool.py` (deleted)
- `docs/ERRORS.md`, `docs/commands/review.md`, `docs/commands/ai.md`, `docs/MCP_TOOLS.md`, `tests/review/test_review_group_analysis.py`, `tests/ai/review/test_pre_analysis_scope.py`

## Feasibility
Confirmed in `src/devops_cli/review/analysis.py:1556-1575`, `src/devops_cli/telemetry/tracer.py:78-84`, and `src/devops_cli/ai/review/pool.py`. Dependency `#8504` is closed on `origin/main`.

## Existing Tool Considered
Uses stdlib `concurrent.futures.ThreadPoolExecutor` via `ContextPropagatingThreadPoolExecutor` (`src/devops_cli/telemetry/tracer.py:78`), already imported in `src/devops_cli/ai/review/pipeline.py`. Zero new library or custom pool code needed.
