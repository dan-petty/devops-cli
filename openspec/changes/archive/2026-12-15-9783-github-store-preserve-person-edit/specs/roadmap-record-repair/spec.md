## ADDED Requirements

### Requirement: Keep a concurrent person edit after a record PATCH

After sending a body `PATCH`, `GitHubRoadmapStore` SHALL read the newest body edits via GraphQL `userContentEdits` to detect a body text edit by another actor between its `GET` and `PATCH`, excluding the store's own `PATCH` edit. When a record write detects a lost edit, it SHALL increment `ROADMAP_RECORD_LOST_EDIT_TOTAL` by 1 and SHALL write its record change once more on the recovered body text.

#### Scenario: Person edit lands between GET and PATCH of a record write
- **WHEN** a person edits the issue body between the store's `GET` and `PATCH` during `set_marks`
- **THEN** the store increments `ROADMAP_RECORD_LOST_EDIT_TOTAL` by 1 and sends one corrective `PATCH`
- **AND** the resulting issue body holds both the person's text and the new record mark

#### Scenario: No person edit occurs
- **WHEN** the store writes a record with no concurrent person edit
- **THEN** the store excludes its own `PATCH` edit, does not increment `ROADMAP_RECORD_LOST_EDIT_TOTAL`, and sends 1 `PATCH`

### Requirement: Refuse a lost edit on a text write or after a second loss

When a write with `text=` (`write_issue_body` or `set_marks(body=...)`) detects a lost body edit, or when a record write detects a second lost body edit in the same call, `GitHubRoadmapStore` SHALL increment `ROADMAP_RECORD_LOST_EDIT_TOTAL` for each detected loss and SHALL raise `RoadmapItemChangedError` without sending another `PATCH`.

#### Scenario: Text write detects a lost person edit
- **WHEN** a person edits the issue body between `GET` and `PATCH` during `write_issue_body`
- **THEN** `ROADMAP_RECORD_LOST_EDIT_TOTAL` increases by 1 and `write_issue_body` raises `RoadmapItemChangedError` after 1 `PATCH`

#### Scenario: Two consecutive lost edits stop after two PATCH requests
- **WHEN** a second person edit lands before the corrective `PATCH` of a record write
- **THEN** `ROADMAP_RECORD_LOST_EDIT_TOTAL` increases by 2, the store raises `RoadmapItemChangedError`, and no third `PATCH` is sent
