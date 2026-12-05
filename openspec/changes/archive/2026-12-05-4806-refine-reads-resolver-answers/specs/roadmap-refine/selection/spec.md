## ADDED Requirements

### Requirement: Changed resolve answers select the item
Refine SHALL select an item again when `resolve.answers_hash` differs from the hash that its last round recorded, even when `body_hash.is_unchanged` returns true.

#### Scenario: New resolve answer selects the item
- **WHEN** A test records an old `resolve.answers_hash` in the refine record, gives the item a new `resolve.answers`, and keeps `body_hash.is_unchanged` true
- **THEN** The refine selection returns the item
