# Design

## Decisions

- **Helper plus scan.** `structured_output_type` gives mypy a bound and gives a clear error at runtime, for example for a model that `create_model` builds. The scan finds a call that skips it. The scan lets `str` (plain text), and a name or attribute `output_type` (a typed parameter or `DecisionPoint.output_type`) pass.
- **Keep the defaults.** `StructuredReply` already lists a defaulted field as required in the schema and keeps the default in validation. The change moves the models to the base only.
- **Dynamic models.** `create_model(..., __base__=StructuredReply)` for the models of Jev, the decision step, the attempt evaluation and the intake. The nested model of the intake duplicate answer gets the base too, because Pydantic applies the config only to the model that sets it.
- **Typed callers.** `investigate[T: StructuredReply]`, `DecisionPoint.output_type` and the `output_type` parameters of the decision step take `StructuredReply`.
- **Strict models.** `ConflictResolution` and `ResolvedConflictFile` keep `frozen=True` and `extra="forbid"` through `_StrictModel` and add the base.

## Rejected alternatives

- **Remove each default.** It breaks callers and the base already gives the schema.
- **A guard in `build_agent`.** The tests build agents with plain models, and the guard cannot see a model that `Agent(...)` gets directly.
- **A pydantic-ai setting.** The alternatives check found none.
- **A custom `model_json_schema`.** It hides the contract and can drift from validation.
