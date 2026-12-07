# Design

## Decisions
- Use `ContextPropagatingThreadPoolExecutor(max_workers=min(len(jobs), capped_concurrency), thread_name_prefix="review-group")` directly inside `run_group_analysis` so worker threads inherit the caller's `ContextVar` trace state both with and without an outer running event loop.
- Collect each `future.result()` in job submission order inside `try`, catching `Exception as exc` to match `return_exceptions=True` expected by `_process_group_job_outcomes` (`DependencyError` re-raises, other exceptions count as failed groups), and call `pool.shutdown(wait=True, cancel_futures=True)` in `finally`.
- Delete `src/devops_cli/ai/review/pool.py`, `ReviewPoolError`, and the three pool constants (`DEFAULT_REVIEW_CONCURRENCY`, `DEFAULT_REVIEW_RATE_LIMIT`, `DEFAULT_REVIEW_RATE_CAPACITY`) while keeping `DEFAULT_REVIEW_MAX_CONCURRENCY` (`pipeline.py` uses it).
- Update `OptionHelp.parallel` and `ReviewCommandHelp.parallel` help strings in `src/devops_cli/lang/en/help.py` without wiring or removing the CLI option itself.

## Rejected alternatives
- **Use plain `concurrent.futures.ThreadPoolExecutor`**: Loses `ContextVar` trace propagation and triggers Ruff `TID251` (`#8504`).
- **Keep `TokenBucketRateLimiter`**: Delays cached replays and fast failures while gateway slots and `max_workers <= 2` already bound concurrency.
