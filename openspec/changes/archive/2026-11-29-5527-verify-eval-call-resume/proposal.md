# Record and Resume Model Calls in Verify Eval

## Why

When `devops roadmap eval verify` hits a transient read-phase `ConnectionResetError` after completing tool calls in a case, the case fails without saving completed calls and `--resume` restarts that case from call 1. Additionally, `model_call_error` does not report which model call index failed.

## What Changes

- Record each completed model call (`call_index`, `result`, and message exchange parts) on `CaseOutcome` in the verify eval JSON report (`stage_verify_eval.py`).
- Pass serialized message history for prior completed calls on `--resume` via `ToolboxClient` -> `investigate(..., message_history=...)`, starting the agent run at the first unrecorded call without repeating completed calls.
- Include `call <index>` in `model_call_error` when `investigate` catches `ModelAPIError`.
- Keep existing `no-replay-after-first-event` gateway stream behavior unchanged.

## Capabilities

### Modified Capabilities

- `roadmap-stage-eval`: Verify eval reports record completed model calls, `--resume` restarts failed cases at the first unrecorded call, and agent model errors include the failing call index.

## Impact

- `src/devops_cli/roadmap/agent_run.py`
- `src/devops_cli/roadmap/refine/refine_investigation.py`
- `src/devops_cli/roadmap/stage/stage_toolbox.py`
- `src/devops_cli/roadmap/stage/stage_verify_eval.py`
- `tests/roadmap/stage/test_roadmap_stage_verify_eval.py`
