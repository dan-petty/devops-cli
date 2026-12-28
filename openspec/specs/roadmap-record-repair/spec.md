# roadmap-record-repair Specification

## Purpose
`GitHubRoadmapStore` verifies that marks written to an issue's job record persist after an update. When concurrent writes overwrite a mark, the store repairs the lost mark by merging it into the current record and writing again.

## Requirements

### Requirement: A lost mark is repaired
`GitHubRoadmapStore` SHALL read the issue record back after sending a `PATCH` request. When any mark that the writer set is missing from the record, the store SHALL read the issue again, merge the missing marks, and send another `PATCH`.

#### Scenario: Two stores interleave one write
- **WHEN** two stores on one GitHub fake read the issue before either sends its `PATCH`
- **THEN** the issue holds the marks of both writers after both operations complete

### Requirement: The repair stops after two rewrites
A record write operation SHALL attempt at most two rewrites after the initial `PATCH`.

#### Scenario: A third miss raises an error
- **WHEN** a mark remains missing after the second rewrite
- **THEN** the store raises `RoadmapRecordMarkLostError` naming the item number and the missing mark

### Requirement: Each repair is logged and counted
Each repaired mark write SHALL emit one log entry and increment the counter `devops_cli_roadmap_record_repairs_total`.

#### Scenario: One repaired write
- **WHEN** one write repairs a missing mark
- **THEN** the counter `devops_cli_roadmap_record_repairs_total` increases by 1 with labels `method` and `mark`

### Requirement: The repair counter is exported
The repair counter SHALL be registered in Prometheus metrics and exported via OTLP.

#### Scenario: Metrics inspection
- **WHEN** a repair occurs during a job execution
- **THEN** `/metrics` includes `devops_cli_roadmap_record_repairs_total`

### Requirement: A person's field change still raises
When a person changed a field label between the store's initial read and its write, the store SHALL raise `RoadmapItemChangedError` before sending any `PATCH`.

#### Scenario: Field modified before write
- **WHEN** a person alters an item field after the store read it
- **THEN** the store raises `RoadmapItemChangedError` and makes no update

### Requirement: Person edit outside record block is restored
When the text outside the record block changes between the read and the `PATCH`, the store SHALL restore the external text and increment `devops_cli_roadmap_record_lost_edit_total`.

#### Scenario: Body text updated concurrently
- **WHEN** a person modifies text outside the record block during an update
- **THEN** the store preserves the person's text and increments `devops_cli_roadmap_record_lost_edit_total` by 1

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

When a write with `text=` (`write_issue_body` or `set_marks(body=...)`) detects a lost body edit, or when a record write detects a second lost body edit in the same call, `GitHubRoadmapStore` SHALL increment `ROADMAP_RECORD_LOST_EDIT_TOTAL` for each detected loss and SHALL raise `RoadmapEditLostError` without sending another `PATCH`. That error SHALL be a kind of `RoadmapItemChangedError`.

#### Scenario: Text write detects a lost person edit
- **WHEN** a person edits the issue body between `GET` and `PATCH` during `write_issue_body`
- **THEN** `ROADMAP_RECORD_LOST_EDIT_TOTAL` increases by 1 and `write_issue_body` raises `RoadmapEditLostError` after 1 `PATCH`

#### Scenario: Two consecutive lost edits stop after two PATCH requests
- **WHEN** a second person edit lands before the corrective `PATCH` of a record write
- **THEN** `ROADMAP_RECORD_LOST_EDIT_TOTAL` increases by 2, the store raises `RoadmapEditLostError`, and no third `PATCH` is sent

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
