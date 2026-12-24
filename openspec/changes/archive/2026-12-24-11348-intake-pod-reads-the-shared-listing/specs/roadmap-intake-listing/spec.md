# roadmap-intake-listing Delta

## MODIFIED Requirements

### Requirement: The intake step reads through the store that it is given
`devops roadmap step intake` SHALL open its store with the listing of `intake_listing()`, in batch mode and in scoped mode. `run_intake_step` SHALL read through the store that it is given, so a pass whose store has a fit snapshot, local or shared, keeps the watermark of that snapshot.

#### Scenario: A scoped intake with a kept snapshot
- **WHEN** a store keeps a snapshot of 250 items, and `run_intake_step` runs with `item_number` 251
- **THEN** the pass sends one listing request with `state=open` and one with `since=<watermark>`, and places issue 251

#### Scenario: The command opens its store
- **WHEN** `devops roadmap step intake` runs, with `--item 1` or without it
- **THEN** it opens one store, and the listing of that store is the listing of `intake_listing()`
