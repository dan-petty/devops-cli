# Proposal: #5424

## Why
Only `LLMClient` (`unified.py` and `structured.py`) calls `with_style_request`, so pydantic-ai `Agent` runs (`build_agent` in `src/devops_cli/ai/client/factory.py`, `devops ai chat`, `investigate` in `refine_investigation.py`, and the implement-step `build_agent` in `implement_step.py`) send instructions without the ASD-STE100 style request (`src/devops_cli/ai/tasks/style_ste100.md`).

## What Changes
- Attach `with_style_request` to the agent `instructions` built by `devops_cli.ai.client.factory.build_agent` (covering static strings, sequences, and empty/default instructions such as `devops ai chat` and `investigate`), avoiding duplication when the style request is already present.
- Apply `with_style_request` to `instructions` in `devops_cli.roadmap.implement.implement_step.build_agent`.
- Add regression tests proving `build_agent`, `implement_step.build_agent`, `devops ai chat`, and `investigate` include the style request.

## Capabilities
- `agent-instructions` (modified)

## Impact
- `src/devops_cli/ai/client/factory.py`: `_styled_instructions` helper and `build_agent` wiring.
- `src/devops_cli/roadmap/implement/implement_step.py`: `with_style_request` on `Coder` instructions.
- `tests/ai/client/test_agent_factory.py`, `tests/roadmap/implement/test_roadmap_implement_step.py`, `tests/commands/test_ai_cmd.py`, and `tests/roadmap/refine/test_roadmap_refine_investigation.py`: test coverage across all four paths.

## Feasibility
Confirmed via `rg -n with_style_request src/` showing only `unified.py` and `structured.py` invoke it, while `factory.build_agent` and `implement_step.build_agent` pass raw instructions directly to `Agent` and `Coder`.

## Existing Tool Considered
`pydantic-ai` (`https://pypi.org/project/pydantic-ai`) is already in use and transmits agent `instructions` on every request; `with_style_request` in `src/devops_cli/ai/client/style_request.py` loads `style_ste100.md`. Wiring the existing helper costs minimal tokens and keeps maintenance near zero.
