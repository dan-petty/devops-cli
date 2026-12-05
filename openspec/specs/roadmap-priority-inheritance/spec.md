# roadmap-priority-inheritance Specification

## Purpose

Propagate priority labels transitively from urgent roadmap items to their open blockers via `devops roadmap step inherit` and the Service sweep, keeping lowered human overrides (#5510).

## Requirements

### Requirement: P0 and P1 transitive priority inheritance
The `inherit` step SHALL raise each open blocker to `P0-Critical` when it blocks a P0 item or two or more P1 items, and to `P1-High` when it blocks a P1 item or two or more P2 items, transitively across blocked-by chains in one topological pass.

#### Scenario: Transitive chains raise open blockers without lowering
- **WHEN** an open blocker blocks an urgent chain of 1 to 3 links
- **THEN** the blocker receives the inherited priority label without ever lowering an equal or higher label

### Requirement: Person lower preservation and record keeping
The `inherit` step SHALL write `inherit.source`, `inherit.at`, one comment naming contributing source items, and `ROADMAP_P0_INFLOW_TOTAL` (`source="inherit"` for P0 raises), and SHALL NOT re-raise a blocker whose `inherit.source` already names every contributing source until a new higher-priority source blocks it.

#### Scenario: Recorded source suppresses repeat raise until a new source appears
- **WHEN** `inherit.source` holds every contributing source for an inherited blocker
- **THEN** no Priority write occurs unless a new unrecorded source triggers a raise

### Requirement: Typed stop on cycles and zero-request dry run
The `inherit` step SHALL exit 1 with a JSON typed stop and zero writes on a blocked-by cycle, SHALL write no Status/Owner/Value/Effort field, and SHALL send zero network requests under `--dry-run`.

#### Scenario: Cycle stops safely
- **WHEN** open blocked-by links contain a cycle
- **THEN** `devops roadmap step inherit` exits 1, outputs one JSON typed-stop line, and performs zero writes
