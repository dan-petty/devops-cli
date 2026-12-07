# Proposal: #8973

## Why

`docs/roadmap/refine.md:9` stated that the refine context reads the first five ADRs of `docs/adr`, which drifted after `#5465` replaced those full ADR texts with an index of ADRs in force. Readers need to know that the context holds only the index and the model calls `read_file` for full ADR text.

## What Changes

- Replace the stale sentence in `docs/roadmap/refine.md` with a concise statement and a link to `openspec/specs/roadmap-refine/context/spec.md`.

## Capabilities

### Modified Capabilities

- None (documentation update aligning with existing `roadmap-refine/context` spec).

## Impact

- `docs/roadmap/refine.md`

## Feasibility

Verified against `_collect_adr_index` and `collect_context` in `src/devops_cli/roadmap/refine/refine.py` and `openspec/specs/roadmap-refine/context/spec.md`.

## Existing Tool Considered

OpenSpec already defines and tests the ADR index rule in `openspec/specs/roadmap-refine/context/spec.md`; linking that spec removes duplicated rule detail from prose with no new check or code.
