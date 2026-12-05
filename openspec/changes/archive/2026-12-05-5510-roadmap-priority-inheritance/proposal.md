# Proposal: #5510

## Why
A blocker of an urgent roadmap item waits in a lower queue when only a person raises its Priority label. The `inherit` sweep step applies the owner rule of 2026-10-17 automatically so every open blocker keeps the right queue order without supervise resources.

## What Changes
- Add the `inherit` sweep step in `src/devops_cli/roadmap/steps/inherit.py` and register `devops roadmap step inherit` via `src/devops_cli/commands/roadmap_step_inherit.py`.
- Add `InheritRecordKey` (`inherit.source`, `inherit.at`) in `src/devops_cli/roadmap/stores/store.py` so a lowered label stays lowered for recorded sources until a new higher-priority source blocks it.
- Register the `inherit` row in `STATUS_LANE_ROWS` (`DEFAULT_DUE_TABLE`) with `CONST_ROADMAP_INHERIT_BATCH_KEYS` for label changes and increment `ROADMAP_P0_INFLOW_TOTAL` with `source="inherit"` on P0 raises.
- Document `inherit` as the second writer of `priority/*` labels in `docs/ROADMAP_WORKFLOW.md` and regenerate reference docs.

## Capabilities
- `roadmap-priority-inheritance`: Transitive priority inheritance for open blockers via `devops roadmap step inherit` and the Service sweep.

## Impact
- `src/devops_cli/roadmap/steps/inherit.py`, `src/devops_cli/commands/roadmap_step_inherit.py`, `src/devops_cli/commands/roadmap_step.py`, `src/devops_cli/roadmap/stores/store.py`, `src/devops_cli/roadmap/run.py`, `src/devops_cli/telemetry/instruments.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/config/defaults.py`, `src/devops_cli/lang/en/help.py`, `docs/ROADMAP_WORKFLOW.md`.

## Feasibility
- Confirmed on `origin/main`: `RoadmapStore.blocked_by`, `RoadmapStore.set_field`, `graphlib.TopologicalSorter`, `STATUS_LANE_ROWS`, and `devops roadmap step` are present.

## Existing Tool Considered
- None found. GitHub issue dependencies give only links, so the step applies the priority rule directly (~100,000 agent tokens, 0.5 day).
