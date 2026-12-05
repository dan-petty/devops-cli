# Proposal: #5430

## Why
The `devops ai agents` template (`src/devops_cli/templates/AGENTS.md.j2`) still carried task detail moved out of `AGENTS.md` and an expanded person-only paragraph, pushing the rendered output for devops-cli to 5,038 characters (above `CONST_AGENTS_MD_MAX_CHARS` = 4,500) without a worst-case size invariant test.

## What Changes
- Trim task-specific detail and the person-only paragraph in `src/devops_cli/templates/AGENTS.md.j2` while keeping all 11 rule titles, the routing table, and every required person-only exception and agent review/retry rule.
- Add an invariant test in `tests/invariants/test_agents_md.py` verifying devops-cli and an 8-hook worst case both stay within `CONST_AGENTS_MD_MAX_CHARS`, preserve all 11 rule titles, and exclude moved task detail.

## Capabilities

### Modified Capabilities
- `agent-instructions`: Keep rendered `AGENTS.md.j2` output within `CONST_AGENTS_MD_MAX_CHARS` across worst-case metadata and verify excluded task detail.

## Impact
- `src/devops_cli/templates/AGENTS.md.j2`
- `tests/invariants/test_agents_md.py`

## Feasibility
Confirmed against `src/devops_cli/templates/AGENTS.md.j2` (rendered 5,038 chars for devops-cli vs `CONST_AGENTS_MD_MAX_CHARS` = 4,500) and `tests/invariants/test_agents_md.py`.

## Existing Tool Considered
Reused existing `generate_instruction_content`, `parse_project_metadata`, and `tests/invariants/test_agents_md.py` checks; no new tool needed for a Jinja2 template trim.
