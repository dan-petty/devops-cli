## MODIFIED Requirements

### Requirement: Near items name the same tool
The near items of an item SHALL be the other items of the same repository whose check names the same tool, the newest check first, at most 5. When a changed item moves tools or updates its check time, the sync SHALL rewrite stored entries of its previous and current tools whose `near` list became stale, writing each affected item at most once per round without counting neighbour writes toward `CONST_ROADMAP_BRAIN_SYNC_MAX_ISSUES`. An entry SHALL NOT name an item of another repository.

#### Scenario: Seven items of one tool
- **WHEN** 7 items of one repository name one tool, with checks of 7 different times
- **THEN** the item hash of the item with the oldest check names the 5 other items with the newest checks, the newest first, and the tool hash names the 7 items

#### Scenario: Item changes tool
- **WHEN** item 3 moves from tool A to tool B while unchanged item 7 stays on tool A and unchanged item 8 stays on tool B
- **THEN** item 7 drops item 3 from its stored `near` list and from `read_digest`, and item 8 adds item 3 to its stored `near` list

#### Scenario: Check time reorders shared tool neighbours once per round
- **WHEN** items 3 and 5 get newer checks in tool A while unchanged item 7 stays on tool A
- **THEN** the sync reorders item 7's `near` list and writes item 7 once without counting neighbour writes against the round issue limit
