# Proposal: #5148 Delete Dead Code Kept by #1910

## Why
Change #1910 deleted unused source symbols except groups awaiting specification updates, documentation updates, test cleanup, or other work. The deferred `commands/pr.py` helpers and #4849 items moved to `#6492` and `#6493`; the remaining dead symbols add maintenance surface with no live caller in `src/`.

## What Changes
- Remove `_event_frames` and `_read_event_stream` from `src/devops_cli/ai/client/streaming.py` and their SSE rows from stream tests.
- Remove `_parse_and_validate_scheme` (`src/devops_cli/core/validation.py`) and `can_transition` / `_VALID_TRANSITIONS` (`src/devops_cli/review/state.py`) with their living spec requirements (`configured-service-urls`, `review-finding-state`) and tests.
- Remove `run_json_subprocess` (`src/devops_cli/core/process.py`) and update `docs/SDLC.md` and `docs/ROUTINE_TASKS.md` to name `run_subprocess` with `extract_json_block`.
- Remove the `ResourceInformer` cache (`src/devops_cli/k8s/informer.py`), `ResourceSubscriptionManager.subscribe` and its listener set (`src/devops_cli/ai/mcp/dispatcher.py`), `AgentRetries` / `AgentStepNode` (`src/devops_cli/ai/agents/context.py`), and `AgentResponse` (`src/devops_cli/ai/agents/models.py`).

## Capabilities
### Modified Capabilities
- `configured-service-urls`: Remove requirement and scenario referencing `_parse_and_validate_scheme`.
- `review-finding-state`: Remove requirement and scenario referencing `can_transition`.

## Impact
- Removes dead source code, obsolete unit tests, and two outdated OpenSpec requirements. No runtime CLI behavior changes.

## Feasibility
- Confirmed zero live callers in `src/` for all listed symbols; deferred #6492/#6493 groups remain untouched.

## Existing Tool Considered
- `uvx vulture src` (vulture 2.16) and `rg` locate dead symbols with no callers; not added as a CI gate per ADR 0004.
