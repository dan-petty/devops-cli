# Spec Delta

## MODIFIED Requirements

### Requirement: The metrics row counts parked items apart from stalled items

The metrics row SHALL count an open Ready or Planned item that neither the stage filter nor the implement row filter selects as parked, and SHALL count it as not stalled. The implement row filter SHALL include the effort set `roadmap.implement.effort`: an item of another or no effort is parked when the stage filter does not select it. It SHALL send `devops_cli_roadmap_parked_items` with the labels `repo` and `phase`, and SHALL send 0 once when the phase empties. No alert SHALL read the gauge.

#### Scenario: A Ready feature with bug-only row filters
- **WHEN** the stage and implement filters take only `type/bug` and `type/security`, and a Ready `type/feature` item is older than the stall limit
- **THEN** the parked count of `ready` is 1 and its stalled count is 0, and the gauge sends 1 for `repo` and `ready`

#### Scenario: A Ready bug with bug-only row filters
- **WHEN** the same filters run, and a Ready `type/bug` item is older than the stall limit
- **THEN** the stalled count of `ready` is 1 and its parked count is 0

#### Scenario: A Planned feature with bug-only row filters
- **WHEN** the same filters run, and a Planned `type/feature` item is older than the stall limit
- **THEN** the parked count of `planned` is 1 and its stalled count is 0

#### Scenario: A Planned bug with a high effort
- **WHEN** the filters take `type/bug` and `type/security`, the implement effort set is `low` and `medium`, and a Planned `type/bug` item with `effort/high` is older than the stall limit
- **THEN** the parked count of `planned` is 1 and its stalled count is 0

#### Scenario: A Planned bug with no effort label
- **WHEN** the same filters and effort set run, and a Planned `type/bug` item with no `effort/*` label is older than the stall limit
- **THEN** the parked count of `planned` is 1 and its stalled count is 0

#### Scenario: A Planned bug with a low effort
- **WHEN** the same filters and effort set run, and a Planned `type/bug` item with `effort/low` is older than the stall limit
- **THEN** the stalled count of `planned` is 1 and its parked count is 0

#### Scenario: A Ready bug with a high effort
- **WHEN** the same filters and effort set run, and a Ready `type/bug` item with `effort/high` is older than the stall limit
- **THEN** the stalled count of `ready` is 1 and its parked count is 0

#### Scenario: A phase that empties
- **WHEN** a phase holds a parked item in one round and holds no item in the next round
- **THEN** the gauge sends 0 once for that `repo` and `phase`, and sends no later sample
