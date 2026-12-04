# Design

## Decisions
1. **Shared `build_agent` + `SystemOneModel` integration (`src/devops_cli/ai/client/factory.py`, `src/devops_cli/ai/jev.py`)**:
   - Skip `with_style_request` when `model` is a `DecisionModel` so ASD-STE100 prose rules are not injected into every System One question as `background` framing.
   - In `_spend_capability`, fall back to `model.base_url` when `served_by` is unset so `PricingRegistry` prices hosted `SystemOneModel` calls, and fail open on ledger write errors like the removed `record_jev_spend` did.
   - Export small shared schema builders (`prompt_for_state`, `choice_type`, `score_type`) in `ai/jev.py` so callers do not duplicate dynamic `Union`/`Annotated` or `IntEnum` construction.
2. **Decision steps & points (`decision_step.py`, `decision_point.py`)**:
   - Represent closed yes/no questions as Pydantic fields with `Annotated[float, Field(ge=0, le=1, description=...)]` (`create_model`), or use `DecisionPoint.output_type` when supplied explicitly.
   - Pass `StructuredContent(state)` for dict digests and plain `str` for string states.
   - Run sync `decide_all` via `agent.run_sync(...)` (`pydantic_graph` keeps one persistent loop per thread, avoiding `BlockingPortal` and `asyncio.run`) and async `adecide_all` via `await agent.run(...)` under `asyncio.gather`. Convert `RunTimedOut` to `TimeoutError` so existing `FailureClass.TIMEOUT` and callers see `TimeoutError`.
   - Missing or invalid answers raise `UnexpectedModelBehavior` inside `DecisionModel`, which `ResolverChain` catches in `FAILED` to record `Resolver.FALLBACK` and `NO_BAND` (`"none"`) without `KeyError`.
3. **Intake (`intake_jev.py`, `intake_jev_shadow.py`)**:
   - Define `ValueLevel(UseEnumMemberDocstrings, IntEnum)` and `EffortLevel(UseEnumMemberDocstrings, IntEnum)` matching `CONST_ROADMAP_JEV_VALUE_LEVELS` and `CONST_ROADMAP_JEV_EFFORT_LEVELS`.
   - Represent `type` from `UseEnumMemberDocstrings` / option descriptions and `duplicates` as a `list[...]` field over shortlist options with `decision_boolean_threshold=CONST_ROADMAP_JEV_DUPLICATE_THRESHOLD`; read confidence, probabilities, and scores from `result.response.provider_details`.
   - Any missing answer raises `UnexpectedModelBehavior` (`FAILED`), which falls back cleanly to the triage model in `on` mode and counts `jev_error` in `shadow` mode.
4. **`ask-jev`, `route_with_jev`, and `jev_completeness`**:
   - Select the Pydantic `output_type` dynamically per call (`choice` pick-one, `score` rubric, or `noul` bounded float / true-false criteria) and invoke `build_agent(...).run_sync(...)`. Keep `build_jev_request` / `jev_request_body` only for dry-run curl preview (`ai_plans.py`).

## Rejected alternatives
- **Keeping `decide_with_jev` as a shim calling `DecisionModel.decide`**: Leaves span, usage, spend hook, and missing-answer validation bypassed.
- **Keeping `BlockingPortal` inside `decision_step.py`**: Violates the no-portal invariant and fails in nested loop edge cases.
- **Constructing `Enum` dynamically with `UseEnumMemberDocstrings` for arbitrary test/repo lists**: `inspect.getsource` cannot inspect dynamic `Enum()` calls and triggers `EnumDocstringsUnavailableWarning`; `Union[Annotated[Literal[...], Field(description=...)]]` preserves per-option descriptions for dynamic sets while static `IntEnum` classes (`ValueLevel`, `EffortLevel`, `ComplexityLevel`, `TestsLevel`) use `UseEnumMemberDocstrings`.
