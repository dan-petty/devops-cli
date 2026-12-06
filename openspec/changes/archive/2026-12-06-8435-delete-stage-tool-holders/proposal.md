# Proposal: #8435

## Why
`src/devops_cli/roadmap/tools.py` still defines the legacy stage toolset holders and 16 stage-only tool entries alongside MCP job-role holders. Removing those obsolete holders and rows aligns `TOOLS` with the three active MCP job roles (`planning`, `implementation`, `review`).

## What Changes
- Remove the obsolete stage holder constants, holder sets, 16 stage-only `TOOLS` rows, and stage exports from `src/devops_cli/roadmap/tools.py`, and update its module docstring to describe only the MCP job roles.
- Update `tests/roadmap/test_roadmap_tools.py` to test active MCP role holders and verify the stage holder and 16 stage-only entries are absent and rejected by `tool_names`.

## Capabilities
- Pure dead-code removal chore (`skip_specs: true`) leaving CLI and MCP role tools unchanged.

## Impact
- `HOLDERS` holds only `('planning', 'implementation', 'review')` and `tool_names('stage')` raises `ValidationError`.

## Feasibility
Confirmed in `src/devops_cli/roadmap/tools.py` and `tests/roadmap/test_roadmap_tools.py`.

## Existing Tool Considered
The alternatives check in `#8435` gives `not-applicable` for this cleanup chore and names no external tool beyond `git grep` and `pytest`.
