# Design

## Decisions
1. **Tool-less wrap-up inside `investigate()` (`src/devops_cli/roadmap/refine/refine_investigation.py`)**:
   - On `UsageLimitExceeded` where `type(stopped) is UsageLimitExceeded` and `"tool_calls_limit"` is named, compute remaining budget via `_wrap_up_limits()` and drop the trailing `interrupted` `ModelRequest` and unexecuted `ModelResponse` via `_trim_aborted_turn()`.
   - Run one wrap-up `agent.run_sync` with `tool_calls_limit=0`, preserving all prior tool returns and prompt-cache prefix while offering only the structured output schema.
   - If the wrap-up still fails to answer without tools (for example a scripted model that repeats tool calls), restore `offered` and keep the original `UsageLimitExceeded` outcome.
2. **Typed `AgentLimitReachedError` and step attribution (`src/devops_cli/ai/client/models.py`, `src/devops_cli/roadmap/failure.py`, `src/devops_cli/roadmap/refine/refine_judge.py`, `src/devops_cli/roadmap/refine/refine.py`)**:
   - Subclass `AIClientError` so callers catching `AIClientError` keep working, while `CLASS_BY_EXCEPTION` maps `AgentLimitReachedError` to `FailureClass.LIMIT_REACHED` (1-hour `RETRY_AFTER`).
   - Carry `step="judge"` on `AIClientError` raised from `refine_judge`, log a `refine_judge` `result=error` line inside `attempt_context()`, and keep `item_caused=False` for review failures so a judge failure never traps an item in `NextStep.EDIT`.

## Rejected alternatives
1. **Raising `CONST_ROADMAP_REFINE_INVESTIGATION_TURN_CALLS` from 4 to a larger constant**:
   - Rejected because any fixed threshold can still be exceeded by a larger parallel batch and would cut tools earlier on normal runs.
2. **Replacing bare `AIClientError` with a non-`AIClientError` exception**:
   - Rejected because refine's candidate handler and existing tests catch `AIClientError`; subclassing preserves the contract while giving accurate failure classification and `reason`.
