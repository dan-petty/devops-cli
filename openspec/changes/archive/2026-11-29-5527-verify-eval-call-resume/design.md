# Design: Verify Eval Per-Call Recording and Resume (#5527)

## Context

- `GatewayCallModel` retries connect failures and pre-first-event stream resets, and intentionally refuses to replay after the first stream event (`openspec/specs/ai-agent-stream-retry/spec.md`).
- In `investigate` (`src/devops_cli/roadmap/refine/refine_investigation.py`), `pydantic_ai`'s `capture_run_messages()` captures every `ModelRequest` and `ModelResponse` of the agent run.
- When a stream cuts mid-response after emitting chunks, `capture_run_messages()` may hold a trailing incomplete `ModelResponse`; stripping a trailing `ModelResponse` when `finished` is `False` leaves the exact completed calls and the pending `ModelRequest`.

## Decisions

1. **Completed call serialization**:
   - Define `CallRecord` (`call_index: int`, `result: dict[str, Any]`, `request: dict[str, Any] | None`, `followup: dict[str, Any] | None`) in `src/devops_cli/roadmap/agent_run.py` using `ModelMessagesTypeAdapter`.
   - `RunTrace` stores `messages: list[ModelMessage]` populated in `RunTrace.absorb` so callers inspect completed calls even when `investigate` raises `AIClientError`.
2. **Resume boundary**:
   - `ToolboxClient` takes optional `history: Sequence[ModelMessage] = ()` and forwards it to `investigate(..., message_history=...)`.
   - When `message_history` is non-empty, `investigate` calls `agent.run_sync(None, message_history=list(message_history), ...)`, starting immediately at the first unrecorded model call.
   - `evaluate_cases` reconstructs `history` from any failed prior `CaseOutcome.calls`.
3. **Call index in `AIClientError`**:
   - Add optional `call_index: int | None = None` to `model_call_error`; `investigate` passes `sum(isinstance(m, ModelResponse) for m in completed) + 1`, formatting `, call <index>` inside the error parenthetical.

## Alternatives Considered

- Automatic retry of whole agent runs or mid-stream calls: rejected per `ai-agent-stream-retry` spec and single-retry-layer rule (#5965).
- Coarse case-level resume only: rejected because completed tool calls in long verification runs are discarded on read resets.
