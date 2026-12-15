# Proposal: #10207

## Why
In live `roadmap-service` runs (for example trace `9fe08018f7a48ede7acc04fb9f4ed87f`), `refine_judge` stopped with `UsageLimitExceeded` when a model emitted a parallel tool-call batch larger than the remaining `tool_calls_limit`, and refine reported that stop as a provider failure (`AIClientError`, `LLM_INFERENCE_ERROR`, `class=provider`, `refine.failed_step="investigate"`).

- `_limit_reached()` in `src/devops_cli/roadmap/refine/refine_investigation.py` removes tools only when fewer than `CONST_ROADMAP_REFINE_INVESTIGATION_TURN_CALLS` (4) calls remain. With 5 calls remaining out of 30, tools stay offered; a batch of 6 parallel calls exceeds `tool_calls_limit` (`25 + 6 = 31 > 30`) before execution and throws away the run with no final verdict turn.
- `_run_review_with_tools()` in `src/devops_cli/roadmap/refine/refine_judge.py` raises bare `AIClientError`, which maps to `FailureClass.PROVIDER` and omits a `refine_judge` error result line inside `attempt_context()`.

## What Changes
- In `investigate()`, catch direct `tool_calls_limit` `UsageLimitExceeded` stops when request budget remains, trim the unexecuted reply and its interrupted request, record `RunLimit.CALLS`, and run one tool-less wrap-up turn (`tool_calls_limit=0`) so the model returns its structured reply. If the wrap-up still fails to answer, keep the original `UsageLimitExceeded` stop.
- Add `AgentLimitReachedError(AIClientError)` (`error_code = "AGENT_LIMIT_REACHED"`) and optional `step` on `AIClientError`, map `AgentLimitReachedError` to `FailureClass.LIMIT_REACHED` with a 1-hour wait in `RETRY_AFTER`.
- In `refine_judge`, map budget/window stops to `AgentLimitReachedError(..., step="judge")` and output-retry stops to `StructuredOutputValidationError(..., step="judge")`, and log a `refine_judge` `result=error` line before re-raising.
- In `refine`, record `failure.step.value` (`judge` vs `investigate`) in `refine.failed_step` and do not mark review failures as `item_caused`.
- Update `docs/roadmap/refine.md`, `docs/ERRORS.md`, and the `roadmap-refine` specs.

## Capabilities
- `roadmap-refine/investigation` (modified: adds tool-less wrap-up on parallel `tool_calls_limit` overshoot)
- `roadmap-refine/review` (modified: typed `AIClientError` with step `judge` and `refine_judge` error result line on stop)
- `roadmap-refine/writes` (modified: `refine.failed_step` records `judge` for review failures and does not mark body text as at fault)

## Impact
- Parallel tool-call overshoots in `investigate()` and `refine_judge` recover on one final tool-less turn instead of failing the round.
- Stopped `refine_judge` runs record accurate `limit_reached` / `parser` failure classes, `refine.failed_step="judge"`, and `refine_judge` error result lines with real tool counts.

## Feasibility
Confirmed against live Tempo trace `9fe08018f7a48ede7acc04fb9f4ed87f`, Loki logs from `roadmap-service`, and `pydantic_ai` 2.81.0 `UsageLimits.check_before_tool_call` behavior.

## Existing Tool Considered
`pydantic_ai_harness.WrapUpAtLimits` predicts tool batches using only the largest batch seen so far (4 in the failing trace), so it cannot prevent a sudden larger parallel batch (6 calls when 5 remain). Handling `UsageLimitExceeded` directly in `investigate()` with one tool-less `agent.run_sync` reuses the existing `PrepareTools` capability and `UsageLimits` with ~60 lines of code (~15k tokens, ~15 min) and covers any batch size.
