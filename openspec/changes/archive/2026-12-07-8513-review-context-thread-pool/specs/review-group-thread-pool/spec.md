# review-group-thread-pool Specification

## Purpose
Execution of review group analysis jobs on `ContextPropagatingThreadPoolExecutor` with trace context propagation, bounded concurrency, job-order error preservation, and removal of the legacy async worker pool.

## ADDED Requirements

### Requirement: Group jobs run on the context thread pool
`run_group_analysis` SHALL run each group job on `ContextPropagatingThreadPoolExecutor` from `devops_cli.telemetry`, preserving caller trace context whether or not an event loop is running on the calling thread.

#### Scenario: Span of a group job under a running loop
- **WHEN** a caller span is active and `run_group_analysis` runs inside `asyncio.run` with `_group_client`
- **THEN** each `ai.llm.chat` span recorded by `otlp` shares the caller's trace id and has a non-empty parent span id

#### Scenario: Span of a group job with no running loop
- **WHEN** a caller span is active and `run_group_analysis` runs directly on a synchronous thread
- **THEN** each `ai.llm.chat` span recorded by `otlp` shares the caller's trace id and has a non-empty parent span id

### Requirement: Group outcomes preserve order, job errors, and DependencyError
`run_group_analysis` SHALL collect outcomes in job submission order, keeping any `Exception` as that job's outcome so `_process_group_job_outcomes` re-raises `DependencyError` and counts other exceptions as failed groups.

#### Scenario: One job fails while others complete
- **WHEN** multiple group jobs run and one raises a non-dependency `Exception`
- **THEN** the other jobs complete and the failing job counts as one failed group without aborting remaining jobs

### Requirement: Group job concurrency is bounded by capped_concurrency
At most `capped_concurrency` group jobs SHALL run simultaneously, defaulting to `DEFAULT_GATEWAY_REVIEW_CONCURRENCY`.

#### Scenario: Two jobs run concurrently at the default gateway cap
- **WHEN** four groups run through `model_fake` with a `threading.Barrier(2)` answer tracking peak concurrency
- **THEN** the peak concurrent count is `2` and `report.failed` is `0`

### Requirement: Legacy pool, exports, constants, and parallel pool wording are removed
`src/devops_cli/ai/review/pool.py`, `ReviewPoolError`, `DEFAULT_REVIEW_CONCURRENCY`, `DEFAULT_REVIEW_RATE_LIMIT`, and `DEFAULT_REVIEW_RATE_CAPACITY` SHALL be removed, `parallel` help strings SHALL not name an async worker pool, and generated docs and snapshots SHALL match.

#### Scenario: Verification checks pass after removal and doc generation
- **WHEN** `devops docs generate`, `tests/ai/mcp/test_mcp_tool_listing.py`, and `ruff check .` run
- **THEN** all checks pass with no references to removed symbols or `async worker pool` in help strings
