## REMOVED Requirements

### Requirement: A new P0 or P1 item has a fast lane
**Reason**: The row `alternatives` writes no check and returns no outcome of an urgent check: it submits one `roadmap-alternatives` Workflow for each item, and the pod writes the check. The last sentence of the requirement named an outcome that no round produces. The selection of the fast lane does not change.
**Migration**: None. The requirement "A round with the urgent key takes only settled P0 and P1 items" carries the same selection without the outcome sentence.

## ADDED Requirements

### Requirement: A round with the urgent key takes only settled P0 and P1 items
A round of the row `alternatives` whose batch holds the key `("internal", "roadmap", "urgent_placed")` SHALL take only P0 and P1 items with no check whose last event of a Priority label is at least 600 seconds old, or that have none. It SHALL take them by priority and then by number, at most 4, and no recheck.

#### Scenario: A settled P1 item and a new P0 item
- **WHEN** item 3 is P1 with its Priority label set 11 minutes ago, item 4 is P0-Critical with its Priority label set 2 minutes ago, item 5 is P2 with no check, and the round holds the key
- **THEN** the round checks item 3 and no other item

#### Scenario: A Priority that moved
- **WHEN** item 3 is P1 with a Priority label set 30 minutes ago and again 3 minutes ago, and the round holds the key
- **THEN** the round does not check item 3

#### Scenario: The label of another family
- **WHEN** item 3 is P1 with its Priority label set 30 minutes ago and the label `type/bug` set 1 minute ago, and the round holds the key
- **THEN** the round checks item 3

#### Scenario: The cap of the fast lane
- **WHEN** 6 settled P1 items and 1 settled P0-Critical item have no check, and the round holds the key
- **THEN** the round checks the P0-Critical item and 3 P1 items, by number
