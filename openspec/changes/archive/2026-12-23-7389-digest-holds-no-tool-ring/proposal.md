# Proposal: #7389

## Why
Two texts promise that the brain digest will hold the ring of a tool (#7389). The project has no store of rings, and the work that had to add one (#4693) is closed without it.

## What Changes
`docs/roadmap/alternatives.md` and the docstring of `src/devops_cli/roadmap/brain_digest.py` keep the fact that the digest holds no ring and no area verdict. They lose the promise. No behavior changes, so the change has no spec delta.

## Capabilities
None. `project-brain/digest` already says that the digest holds no ring while the index holds none.

## Impact
No reader waits for a ring. The change fits one pull request.

## Feasibility
- `HeldTool` in `src/devops_cli/roadmap/brain_index.py` holds only `tool_id` and `name`.
- `openspec/specs/project-brain/digest/spec.md` and the note of 2026-11-28 in ADR 0023 state the same gap.

## Existing Tool Considered
None is necessary. The change removes two sentences.
