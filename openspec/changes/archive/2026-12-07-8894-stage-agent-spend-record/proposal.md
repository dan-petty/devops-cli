# Proposal: #8894

## Why
`build_stage_agent` builds the stage agent without the factory spend capability, and `agent.run_sync` in `stage_job_phases.py` does not call `record_run_spend`. The spend ledger and telemetry counters record zero tokens and zero USD cost for stage Job calls.

## What Changes
- Rename `_spend_capability` to `spend_capability` in `src/devops_cli/ai/client/factory.py` and keep the `create_agent` call site aligned.
- Add `spend_capability("agent_run", "stage")` to the capability list of `build_stage_agent` in `src/devops_cli/roadmap/stage/stage_agent.py`.
- Update `openspec/specs/ai-spend-pricing/spec.md` and `openspec/specs/roadmap-stage/phases/spec.md`.

## Capabilities
- `ai-spend-pricing`: Reference public `spend_capability` instead of `_spend_capability`.
- `roadmap-stage/phases`: Require `build_stage_agent` to record one spend entry for each completed model request, also when a run raises later.

## Impact
- `src/devops_cli/ai/client/factory.py`
- `src/devops_cli/roadmap/stage/stage_agent.py`
- `tests/roadmap/stage/test_roadmap_stage_agent.py`
- `tests/roadmap/stage/test_roadmap_stage_agent_phase.py`

## Feasibility
Confirmed against `src/devops_cli/ai/client/factory.py:199,335`, `src/devops_cli/roadmap/stage/stage_agent.py:89-117`, and `src/devops_cli/roadmap/stage/stage_job_phases.py:760-772`.

## Existing Tool Considered
Reused `spend_capability` in `src/devops_cli/ai/client/factory.py` backed by pydantic-ai `Hooks` (`before_model_request` and `after_model_request`). Rejected post-run `record_run_spend` because failed runs require `capture_run_messages` and miss per-request timing.
