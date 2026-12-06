# Proposal: #8395

## Why
`devops roadmap intake --title ... --confirm` can hang up to 3600 s per model call and fail immediately without retrying transient gateway 5xx errors or writing `--timing-json` on failed runs. Reporting p95 durations and bounding each call and overall intake run enforces a predictable 2-minute budget.

## What Changes
- Add `call_timeout_s` (45), `max_attempts` (2), `backoff_s` (2), and `total_timeout_s` (120) to `RoadmapIntakeConfig` (`roadmap.intake`) with matching defaults in `src/devops_cli/config/defaults.py`.
- Pass `timeout=call_timeout_s` from `GatewayIntakeModel.propose` to `ProposalClient.chat_structured`, retry retryable non-timeout HTTP 5xx `AIClientError` replies using `tenacity.Retrying` with `is_retryable_status_code` and `clock.sleep`, enforce `TimeBudget` (`total_timeout_s`) before `embed` and `propose` model calls, and name the phase (`embed` / `propose`) in `ModelGatewayUnreachableError`.
- Write `--timing-json` in a `finally` block inside `_intake` (`src/devops_cli/commands/roadmap_jobs.py`) so failed runs still record completed phases before exiting.
- Extend `render_timing_report` (`src/devops_cli/roadmap/intake/timing.py`) with a `p95 (n=<N>)` row (nearest-rank) and `started_at` window summary when `n >= 20`, or a `low sample (n=<N>)` p95 placeholder row when `0 < n < 20`.

## Capabilities
- `roadmap-intake-timing`: Bounds model call and overall run timeouts, retries retryable 5xx proposal errors, records `--timing-json` on failed runs, and reports nearest-rank `p95` or `low sample` in `devops roadmap intake-timing`.

## Impact
- Slow or transient gateway 503/5xx errors recover automatically after `backoff_s`, while persistent failures or timeouts fail fast within 120 s naming the failing phase and status.
- `--timing-json` captures phase timings on both successful and failed CLI intake runs.

## Feasibility
Confirmed in `src/devops_cli/roadmap/intake/intake_model.py`, `src/devops_cli/ai/client/structured.py`, `src/devops_cli/ai/retries/__init__.py`, `src/devops_cli/roadmap/time_budget.py`, `src/devops_cli/roadmap/intake/timing.py`, and `src/devops_cli/commands/roadmap_jobs.py`.

## Existing Tool Considered
The alternatives check of 2026-12-04 (`not-applicable`, class perf) found no external tool needed. The implementation reuses maintained libraries and existing project primitives: `httpx2` per-call `timeout` via `chat_structured(timeout=...)`, `tenacity` (`9.1.4`) with `is_retryable_status_code` and `clock.sleep`, and `TimeBudget` (`src/devops_cli/roadmap/time_budget.py`). Wiring these existing building blocks adds ~400 tokens and ~20 minutes rather than building new retry or deadline machinery (~2,000 tokens / 30 minutes).
