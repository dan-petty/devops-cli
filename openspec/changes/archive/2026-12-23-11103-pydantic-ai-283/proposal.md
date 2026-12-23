# Proposal: #11103

## Why
pydantic-ai 2.83.0 and pydantic-ai-harness 0.83.0 do not work with two parts of the code (#11103). The harness renames a private class that `phases/agent.py` imports, and pydantic-ai deprecates a rubric that it infers from whole numbers.

## What Changes
- `TaskWindowModel` in `src/devops_cli/ai/models/task_window.py` reports the window of the task as the public `context_window` of the model. The implement agent and the stage agent use it, and `windowed()` goes.
- `ComplexityLevel`, `ValueLevel` and `EffortLevel` use `UseAsRubric`, and `score_type` returns `Rubric(levels)`.
- The tests expect `OutputRetriesExceeded` and `ToolRetriesExceeded`, the new subclasses of `UnexpectedModelBehavior`.

## Capabilities
None. The agents clear old tool results at the same token count as before.

## Impact
The warning of a stopped investigation shows the name of the subclass. A search over old records needs both names. The change fits one pull request.

## Feasibility
- `Coder` 0.83.0 reads `model.context_window` before its own default of 200,000 tokens.
- `WrapperModel` passes the deadline, the stream, the settings and the unknown attributes of `GatewayCallModel` on.
- Only a durable run records a window in the history, and these agents run with none.

## Existing Tool Considered
`WrapperModel`, `UseAsRubric` and `Rubric` of pydantic-ai, all public.
