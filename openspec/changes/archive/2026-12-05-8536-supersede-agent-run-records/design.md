# Design

## Decisions
- The planner run Job, `PLANNER_TEMPLATE` and their tests stay. The owner decision of 2026-12-04 names the controls of this Job for the review scan Job (#8730). A delete now and a new copy in #8730 change the same files two times.
- The accepted risk of the owner is a Bad consequence of ADR 0058 and one row of `SECURITY.md`. The record adds no egress restriction.
- `retire_capabilities: true` in `.openspec.yaml` lets the archive delete `openspec/specs/roadmap-run-output/spec.md`.

## Rejected alternatives
- Delete the planner run Job in this change: #8730 needs the same controls.
- Delete the spec file by hand: only `openspec archive` writes a spec.
