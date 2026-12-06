## MODIFIED Requirements

### Requirement: A refine round skips an item that changed since the read
A refine round in the Service SHALL NOT write the body, the marks or the Status of an item that a person or another job changed between the read and the write, and SHALL NOT fail for it. The next round SHALL read the item again. The change is a write that the store refuses with `RoadmapItemChangedError`, or a body that differs from the one that the round read, outside the refine section or in it.

#### Scenario: The Status of an item changes during the round
- **WHEN** a person moves item 2 of 3 to Blocked while the model works on it
- **THEN** items 1 and 3 are written, item 2 gets no write and one INFO line, the round ends with `taken=3`, `written=2` and `failed=0` and raises no error, and the next round takes item 2 again

#### Scenario: Another write failure
- **WHEN** the write of item 2 fails with another `GitHubOperationError`
- **THEN** the round raises `RoadmapRefineError` that names item 2

#### Scenario: The refine section changes during the round
- **WHEN** a person changes one word between the markers of the refine section of item 2 of 3 while the model works on it
- **THEN** item 2 gets no write, its body keeps the section of the person, and the next round takes item 2 with that section
