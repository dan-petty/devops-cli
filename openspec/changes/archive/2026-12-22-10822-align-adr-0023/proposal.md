# Proposal: #10822

## Why
Superseded ADR 0023 mentions a `brain-events` stream, which contradicts `openspec/specs/project-brain/upkeep/spec.md` and `src/devops_cli/roadmap/brain_proposals.py` (ids-only `brain_accept` JSON log line).

## What Changes
- Add one dated `Status History` line to ADR 0023 stating that the brain keeps no `brain-events` stream and logs `brain_accept` JSON lines, citing both `openspec/specs/project-brain/upkeep/spec.md` and `src/devops_cli/roadmap/brain_proposals.py`.
- Leave the hash-locked body of ADR 0023 unchanged.

## Capabilities
- `adr-0023-alignment`: Aligns ADR 0023 Status History with the brain upkeep spec.

## Impact
Documentation only. `tests/invariants/test_adr_records.py` remains green.

## Feasibility
Verified against `openspec/specs/project-brain/upkeep/spec.md` and `src/devops_cli/roadmap/brain_proposals.py`.

## Existing Tool Considered
Updates the Status History section of ADR 0023 directly; no new tool or code needed.
