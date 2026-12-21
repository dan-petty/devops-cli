# Proposal: #10865

## Why

The refine job of item #9701 failed 10 times in a row with `result=error class=provider infra=true` (#10865). In 7 of the 10 attempts the total was 166621 to 166628 tokens with 35556 input tokens, so each reply used 131072 output tokens: the output token limit cut the reply. The Service read each failure as a cut of the provider and took the item again and again.

Cause: `run_structured_output` (`src/devops_cli/ai/client/structured.py`) changes each `UnexpectedModelBehavior` whose cause is not a validation error into a bare `AIClientError("Model '…' structured reply failed.")`. pydantic-ai raises `OutputTokenLimitExceeded`, a kind of `UnexpectedModelBehavior`, when the output token limit cuts a reply that holds no output. `CLASS_BY_EXCEPTION` (`src/devops_cli/roadmap/failure.py`) gives a bare `AIClientError` the class `provider`, which is in `INFRA_CLASSES`. The model answered, so the fault is in the reply and not in the provider.

## What Changes

- `run_structured_output` raises the new error `OutputTokenLimitError` (error code `OUTPUT_TOKEN_LIMIT`) for `OutputTokenLimitExceeded`, before it reads the cause of the error. The error keeps the output token limit of the call (`limit`, None for the default of the provider) and the output tokens of the last reply (`output_tokens`). Its `reason` names both and holds no reply text. A cut JSON reply, which pydantic-ai raises with a `ValidationError` as its cause, also gives this error and not a schema error.
- `CLASS_BY_EXCEPTION` gives `OutputTokenLimitError` the existing class `output_cap`, which is not in `INFRA_CLASSES` and whose action is `raise_limit`. `RETRY_AFTER` gives `output_cap` a wait of 6 hours, as for `parser`: the same prompt with the same limit gives the same cut reply.
- Refine counts a reply that the output token limit cut as a failure that the item caused (`RefineFailure.item_caused`), as for a reply that never validates: the first one records the body hash as failed, and a second one on the same body settles the item until a body edit (#1526).
- The job result line, the error catalog and the failure taxonomy are observable behavior, so the change carries a spec delta: 2 modified requirements in `roadmap-failure-taxonomy`.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-failure-taxonomy`: "An exception type gives a failure class" maps `OutputTokenLimitError` to `output_cap`, and "A failure class has a wait" gives `output_cap` 6 hours.

## Impact

- Source: `src/devops_cli/ai/client/models.py`, `src/devops_cli/ai/client/structured.py`, `src/devops_cli/ai/client/__init__.py`, `src/devops_cli/roadmap/failure.py`, `src/devops_cli/roadmap/refine/refine.py`, `src/devops_cli/server/counter_series.py` (comment only).
- Tests: `tests/ai/client/test_ai_client_structured.py`, `tests/roadmap/test_roadmap_failure.py`, `tests/roadmap/refine/test_roadmap_refine_failure_class.py`, `tests/telemetry/test_service_counter_series.py`.
- The job counter of the Service seeds each class of `CLASS_BY_EXCEPTION` but `plan_defect`, so it seeds `output_cap` too: a row has 13 label sets, and 19 rows of 9 repositories give 2223 label sets, inside the budget of 2,500.
- Documents: `docs/ERRORS.md` (written by `uv run devops docs generate`), `docs/ROADMAP_WORKFLOW.md`, `docs/roadmap/stage.md`, the pydantic-ai page of the knowledge base.
- The stage, intake, consolidate, alternatives and refine-review jobs read the class through `failure_class_of`, so each of them gets `output_cap` for this error with no other change. No new setting, dependency or egress.

## Feasibility

**Premise verdict:** holds

- pydantic-ai `OutputTokenLimitExceeded` is a subclass of `UnexpectedModelBehavior`, and `IncompleteToolCall` is a subclass of it (`pydantic_ai/exceptions.py:1529-1546` of the installed version). The agent raises it in `_end_without_output` when the finish reason is `length` (`pydantic_ai/_agent_graph.py:6211-6215`), and raises it from the `ValidationError` of cut JSON text (`pydantic_ai/_agent_graph.py:6686`).
- `AgentRunError.conversation` holds the messages of the failed run once the error leaves `run` (`pydantic_ai/exceptions.py:356-372`), so the last `ModelResponse` gives `usage.output_tokens`.
- The class `output_cap` exists with the action `raise_limit` and is not in `INFRA_CLASSES` (`src/devops_cli/roadmap/failure.py`, `src/devops_cli/roadmap/job_result.py`). Before this change no stop site gave it.
- The new tests fail on the base of this branch and pass with the change.

## Existing Tool Considered

pydantic-ai already detects the cut reply and raises `OutputTokenLimitExceeded`; this change uses that type and reads the token count from `AgentRunError.conversation`. It builds no detection of its own. It deletes no internal code: the bare `AIClientError` stays for other model behavior faults.
