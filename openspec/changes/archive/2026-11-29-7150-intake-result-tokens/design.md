# Design: Log tokens on intake result lines

## Decisions

1. **Measure tokens via `attempt_context` inside `_Planner`**: All real `GatewayIntakeModel` and `JevIntakeModel` calls report token usage through `record_attempt_ai`, which populates `AttemptContext.tokens`. Measuring around `_embed` and each `_decide` captures exact token usage across model implementations without breaking the `IntakeModel` Protocol or existing test doubles.
2. **Equal batch attribution with remainder on the first checked candidate**: Dividing `embed_ctx.tokens` with `divmod(total, checked_count)` guarantees the sum across candidates equals the batch total and unchecked candidates receive `0`.
3. **Default `tokens: int = 0` on `IntakeDecision`**: Keeps `duplicate_eval.py` and existing test constructors unchanged without extra parameters.
