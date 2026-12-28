# roadmap-record-repair Specification Delta

## ADDED Requirements

### Requirement: Refuse a new body made from an older text
`set_marks`, `set_field` and `set_fields` with a `body` SHALL replace only the text that the Item was read with. When the issue holds another text outside the record block at the write, the store SHALL raise `RoadmapItemChangedError` that names the item, before any `PATCH`. The close of an open block that a record write adds SHALL be no change. A write with no `body` SHALL keep the new text.

#### Scenario: Another job writes its block before the write
- **WHEN** a job reads an item, another job adds its block, and the first job writes a body that it made from its read
- **THEN** the store raises `RoadmapItemChangedError`, sends no `PATCH`, and the issue keeps the block

#### Scenario: A write of marks after a change of the text
- **WHEN** another job adds its block to the body, and the first job writes marks with no body
- **THEN** the issue holds the block and the marks

#### Scenario: An open block that the store closed
- **WHEN** the check-out of a job closes a code fence with no end, and the job writes a body that it made from its read
- **THEN** the store writes the body

## MODIFIED Requirements

### Requirement: Refuse a lost edit on a text write or after a second loss

When a write with `text=` (`write_issue_body` or `set_marks(body=...)`) detects a lost body edit, or when a record write detects a second lost body edit in the same call, `GitHubRoadmapStore` SHALL increment `ROADMAP_RECORD_LOST_EDIT_TOTAL` for each detected loss and SHALL raise `RoadmapEditLostError` without sending another `PATCH`. That error SHALL be a kind of `RoadmapItemChangedError`.

#### Scenario: Text write detects a lost person edit
- **WHEN** a person edits the issue body between `GET` and `PATCH` during `write_issue_body`
- **THEN** `ROADMAP_RECORD_LOST_EDIT_TOTAL` increases by 1 and `write_issue_body` raises `RoadmapEditLostError` after 1 `PATCH`

#### Scenario: Two consecutive lost edits stop after two PATCH requests
- **WHEN** a second person edit lands before the corrective `PATCH` of a record write
- **THEN** `ROADMAP_RECORD_LOST_EDIT_TOTAL` increases by 2, the store raises `RoadmapEditLostError`, and no third `PATCH` is sent
