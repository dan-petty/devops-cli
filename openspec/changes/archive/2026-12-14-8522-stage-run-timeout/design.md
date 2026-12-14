# Design

## Context

`pydantic-ai` supports `Agent.run_sync(timeout=seconds)` raising `RunTimedOut` (a subclass of `AgentRunError` and `TimeoutError`), and `devops_cli.github.session_transport` already retries transient GET errors (5xx, rate limit, lost connection).

## Decisions

1. **Stage Coder timeout**: Compute `max(0.0, (inputs.deadline - datetime.now(UTC)).total_seconds())` immediately before `agent.run_sync(...)` after `_ready_workspace`, map `RunTimedOut` to `StageEnd.TIMEOUT`, and remove `within_budget` and `deadline` from `build_stage_agent`. Keep `TimeBudget` for `kill_of` and `RoadmapTimeBudgetError` for intake. Keep Kilo branch unchanged.
2. **Fix-checks in-process end time**: `prepare_round` writes `ends = datetime.now(UTC) + timedelta(seconds=step_time_limit_seconds)` into `AgentInput`. `agent_phase` passes `ends` via `AgentRequest`. `run_agent` checks time left before hook install, caps hook install and each hook run at `min(command_timeout_seconds, seconds_left)`, passes `timeout=seconds_left` to `Agent.run_sync`, and classifies expiry or `RunTimedOut` as `FailureClass.TIMEOUT`. Implement passes `ends=None`.
3. **Single job-time read**: Replace the 2-iteration loop in `_time_premise_of` with one `check_job_time(...)` call.
4. **Stage margin value**: Keep `CONST_ROADMAP_STAGE_JOB_MARGIN_SECONDS = 1800` for publish and update all descriptions to drop "one more model run".
