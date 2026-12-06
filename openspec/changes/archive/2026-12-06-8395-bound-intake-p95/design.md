# Design

## Decisions
- **Timeouts, retries, and budget bounds**: Configure `call_timeout_s=45`, `max_attempts=2`, `backoff_s=2`, and `total_timeout_s=120` on `RoadmapIntakeConfig`. One proposal call fits within 45 s; one retry after 2 s still leaves time for embedding and local phases inside the 120 s budget.
- **Retry filter on `AIClientError`**: Only retry `AIClientError` when `not exc.timed_out and exc.status is not None and is_retryable_status_code(exc.status)` via `tenacity.Retrying(..., sleep=clock.sleep, reraise=True)`. Timeouts and 4xx/validation errors fail immediately without sleeping.
- **Phase and status in errors**: `GatewayIntakeModel.embed` names `embed` and `GatewayIntakeModel.propose` names `propose` (plus `HTTP <status>` when present) in the `ModelGatewayUnreachableError` consequence. Total-budget expiration raises `RoadmapTimeBudgetError` naming `roadmap.intake.total_timeout_s` and the phase (`propose`). The budget bounds one issue: `embed` starts it for the first issue of a round and each `propose` starts a new one for the next, so a round of several issues does not run out of budget.
- **Timing persistence on error**: `_intake` records `--timing-json` in a `finally` handler around `plan_intake`/`apply_intake` so interrupted runs still log completed phase timings.
- **Nearest-rank p95 with `n >= 20`**: `render_timing_report` computes nearest-rank `(95 * n + 99) // 100 - 1` sorted index for each phase, `other`, and `total` when `n >= 20`, labeled `p95 (n=<n>)` with a window summary line showing `first` and `last` `started_at`. When `0 < n < 20`, it emits `low sample (n=<n>)` with empty value cells.

## Rejected alternatives
- **Write a custom retry loop or timer**: Duplicates `tenacity`, `httpx2` per-request timeout, and `TimeBudget`.
- **Linear interpolation for p95**: Invents durations not observed in actual runs.
- **Raise an overall timeout without per-call timeout**: Hangs until the total budget expires without identifying whether embed or propose stalled.
