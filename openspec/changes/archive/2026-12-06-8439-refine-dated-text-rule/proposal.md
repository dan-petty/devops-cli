# Proposal: #8439

## Why
Roadmap refine cited an archived OpenSpec change (`openspec/changes/archive/`) and an issue body as the source of a live Qdrant version after the cluster had already upgraded (#7755, #4971). The shared refine prompt (`src/devops_cli/ai/tasks/roadmap_refine_reply.md`) did not warn that dated texts record a value only on their date, and the `search_code` tool description in `src/devops_cli/roadmap/refine/refine_investigation.py` did not note that the archive holds past plans rather than the current state.

## What Changes
- Update `src/devops_cli/ai/tasks/roadmap_refine_reply.md` at `sources` and `suspected_block` with a neutral STE100 rule distinguishing dated texts (issue bodies, files under `openspec/changes/archive/`, changelog entries, and test fixtures) from current sources, requiring a live-value first-read acceptance criterion when no current source pins a live value, and forbidding a `suspected_block`, `deferred` part, or `person` question on it.
- Update the `search_code` tool docstring in `src/devops_cli/roadmap/refine/refine_investigation.py` to state that `openspec/changes/archive/` holds past plans and not the current state.
- Add tests in `tests/roadmap/refine/test_roadmap_refine_proposal.py` and `tests/roadmap/refine/test_roadmap_refine_investigation.py` verifying the prompt rule and tool description.

## Capabilities
- `roadmap-refine/proposal`: Restrict dated texts to history facts and require a first-read criterion instead of a block, deferral, or person question for unpinned live values.
- `roadmap-refine/investigation`: State in the `search_code` description that `openspec/changes/archive/` holds past plans and not the current state.

## Impact
- Prompts and refine investigation tool descriptions across repositories refined by the Service.
- No runtime API or schema changes; refine jobs immediately receive the updated instructions on next run.

## Feasibility
Confirmed in `src/devops_cli/ai/tasks/roadmap_refine_reply.md` (lines 15 and 20) and `src/devops_cli/roadmap/refine/refine_investigation.py` (`search_code` docstring at lines 387-397). Verified that both files are tested offline under `tests/roadmap/refine/`.

## Existing Tool Considered
No open, maintained tool covers this need. Alternatives check of 2026-12-06 recorded `verdict: none` because prompt regression tools (such as `promptfoo`) test prompt outputs and temporal knowledge graphs (such as Graphiti) index facts, while neither prevents a model from citing dated repository texts as current cluster state. Building a deterministic archive-blocker in Python (~2k tokens) would drop legitimate history facts; adding a neutral prompt rule and description note (~20 lines, ~300 tokens, <15 min) directly solves the cause.
