# Proposal: #6443

## Why
When an issue proposes to adopt a tool (such as #4899 naming `rumdl` or #4597 naming `yesoreyeram-infinity-datasource`), the model often sets `in_use: false` because the tool is not yet in use, causing the alternatives check to record `covers` and refine to ask a no-choice person question (`Adopt the tool or keep the item`).

## What Changes
- Extract a shared `item_names_tool(title, body, tool_url, *tool_names)` helper in `src/devops_cli/roadmap/alternatives.py` matching tool URL project/name and `tool_name` in `title` and `_person_text(body)`.
- Return `Verdict.IN_USE` in `_verdict_of` when the item names a `covers`/`partly` tool even if `reply.in_use` is `false`.
- Record `reply.tool_name` in the block `Tool:` line and `alternatives.tool_name` (`AlternativesRecordKey.TOOL_NAME`).
- Update `covers_question` and `_covering_tool` in `src/devops_cli/roadmap/refine/refine.py` to skip the adopt-or-keep question when the item text names the tool of the recorded check.
- Update `src/devops_cli/ai/tasks/roadmap_alternatives.md` so `in_use` includes tools named as the proposed solution.

## Capabilities

### Modified Capabilities
- `roadmap-alternatives`: Named covering tools resolve to `in-use`, write `tool_name` to the block and record key, and use a shared name check.
- `roadmap-refine/alternatives`: Skip the adopt-or-keep person question when the item already names the covering tool.

## Impact
`src/devops_cli/roadmap/alternatives.py`, `src/devops_cli/roadmap/refine/refine.py`, `src/devops_cli/roadmap/stores/store.py`, `src/devops_cli/ai/tasks/roadmap_alternatives.md`, and roadmap tests.

## Feasibility
Confirmed against `alternatives.py`, `refine.py`, `store.py`, and `roadmap_alternatives.md`.

## Existing Tool Considered
No external library applies to this internal roadmap verdict/refinement check; reuses the existing `names()` matcher and `extract_section_and_outside` helpers.
