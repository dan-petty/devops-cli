## ADDED Requirements

### Requirement: An item with an open dependency is not stalled
`is_stalled` SHALL return false for an item whose Dependencies section or quoted dependency title names an open issue, by the same rule that the stage and implement jobs use. An item with no open dependency that meets the other stall conditions SHALL remain stalled.

#### Scenario: An item with an open dependency
- **WHEN** an item is older than `roadmap.stall.hours` with no running unit, no claim and no person cause, and its Dependencies section names an open issue
- **THEN** `is_stalled` returns false, `stalled_items` omits the item, and the stalled count of its phase is 0

#### Scenario: An item with a closed dependency
- **WHEN** the same item names an issue that is closed
- **THEN** `is_stalled` returns true and `stalled_items` includes the item

#### Scenario: A real stall with no dependency
- **WHEN** an item is older than `roadmap.stall.hours` with no running unit, no claim, no person cause and no open dependency
- **THEN** `is_stalled` returns true and the stalled count of its phase is 1
