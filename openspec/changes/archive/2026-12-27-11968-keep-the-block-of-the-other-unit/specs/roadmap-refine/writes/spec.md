# roadmap-refine/writes Specification Delta

## MODIFIED Requirements

### Requirement: A refine round skips an item that changed since the read
A person or another job can change an item between the read and the write of a refine round. The round SHALL write at most its check-in with the result `changed` for that item. It SHALL NOT write the body, another mark or the Status, and SHALL NOT fail for it. The next round SHALL read the item again. The change is a write that the store refuses with `RoadmapItemChangedError`, or a body that differs from the one that the round read, outside the refine section or in it.

#### Scenario: The Status of an item changes during the round
- **WHEN** a person moves item 2 of 3 to Blocked while the model works on it
- **THEN** items 1 and 3 are written, item 2 gets at most the check-in and one INFO line, the round ends with `taken=3`, `written=2` and `failed=0` and raises no error, and the next round takes item 2 again

#### Scenario: Another write failure
- **WHEN** the write of item 2 fails with another `GitHubOperationError`
- **THEN** the round raises `RoadmapRefineError` that names item 2

#### Scenario: The refine section changes during the round
- **WHEN** a person changes one word between the markers of the refine section of item 2 of 3 while the model works on it
- **THEN** item 2 gets no write, its body keeps the section of the person, and the next round takes item 2 with that section

#### Scenario: The alternatives check writes its block after the body check of refine
- **WHEN** the alternatives job writes its block after refine compared the body and before refine writes its wait section
- **THEN** the body keeps the block, and the record holds the check-in `changed` and no unit
- **AND** refine posts no comment, and the next round does not wait for the check

#### Scenario: The Status changes before the record of a failed job
- **WHEN** the job of a Ready item with a new covering tool fails, and a person moves the item to Blocked before the write
- **THEN** the item stays Blocked, and the record holds the check-in `changed` and no unit

#### Scenario: The item comes from an older listing
- **WHEN** the body of an item changed after the listing of the round and before the round read the body
- **THEN** refine writes the item
