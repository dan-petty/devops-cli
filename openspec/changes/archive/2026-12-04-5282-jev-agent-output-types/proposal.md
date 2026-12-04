# Proposal: #5282

## Why
Every live Jev path builds a `DecisionRequest` by hand and calls `DecisionModel.decide()` directly through custom event-loop glue (`BlockingPortal` in `src/devops_cli/ai/jev.py` and `asyncio.run` in `src/devops_cli/roadmap/decision_step.py` and `src/devops_cli/roadmap/intake/intake_jev.py`). Direct calls bypass pydantic-ai's `Agent` path, losing automatic `decide` span instrumentation, request limits, `RunUsage` spend tracking via `build_agent`, and `UnexpectedModelBehavior` validation when an answer is missing. Legacy `stage_jev_screen.py` was already removed in #8332, leaving decision points, intake, ask-jev, routing, and completeness as the live callers.

## What Changes
- Move live Jev callers (`src/devops_cli/roadmap/decision_step.py`, `src/devops_cli/roadmap/decision_point.py`, `src/devops_cli/roadmap/intake/intake_jev.py`, `src/devops_cli/roadmap/intake/intake_jev_shadow.py`, `src/devops_cli/ai/jev_ask.py`, `src/devops_cli/ai/jev.py`, and `src/devops_cli/roadmap/jev_completeness.py`) onto `build_agent(model, output_type=..., ...)` with typed Pydantic output models.
- Support bounded probability floats (`Field(ge=0, le=1)`) in decision steps/points (`band_of` compares raw probabilities against fitted cuts), `IntEnum` rubrics and `UseEnumMemberDocstrings` / option-described pick-one and `list` fields in intake, and kind-selected output models in `ask-jev`.
- Remove ASD-STE100 prose-writing instructions and add `DecisionModel` spend-endpoint pricing/error safety in `src/devops_cli/ai/client/factory.py`.
- Delete `jev_portal`, `reset_jev_portal`, `decide_with_jev`, `record_jev_spend`, and all `asyncio.run` / `BlockingPortal` glue from `src/devops_cli/ai/jev.py`, `src/devops_cli/roadmap/decision_step.py`, and `src/devops_cli/roadmap/intake/intake_jev.py` (plus the obsolete reset entry in `tests/conftest.py`).
- Sync `src/devops_cli/ai/knowledge_base/devops_cli/libraries/decision_models.md` with the portal removal.

## Capabilities
- Modified: `ai-jev-decide`, `decision-steps`, `decision-workflows`, `roadmap-intake-jev`, `ai-ask-jev`

## Impact
- Decision points, intake, ask-jev, completeness, and routing gain native `decide` spans (with `include_content=False`), per-request limit checks, `RunUsage`, automatic `build_agent` spend tracking, and `UnexpectedModelBehavior` fallbacks on partial replies without maintaining event-loop portal glue.
- Existing cut files stay unchanged; `#5273` handles live refits.

## Feasibility
Confirmed against `pydantic-ai` 2.77.0 in `.venv` (`SystemOneModel` / `DecisionModel`): `Agent.run_sync` reuses a persistent thread-local loop across repeated calls, `Agent.run` runs natively inside active loops, `Field(ge=0, le=1)` maps to `NoulQuestion` returning raw probabilities, `IntEnum` / `Enum` / `list` fields populate `provider_details`, missing answers raise `UnexpectedModelBehavior`, and `InstrumentationSettings(include_content=False)` omits state and question text on `decide` spans.

## Existing Tool Considered
Using `pydantic-ai`'s built-in `DecisionModel` integration via `Agent` and `SystemOneModel` with `output_type` instead of custom request construction and event-loop portal glue. No custom library is needed. Cost: ~0.5M tokens and ~3 hours.
