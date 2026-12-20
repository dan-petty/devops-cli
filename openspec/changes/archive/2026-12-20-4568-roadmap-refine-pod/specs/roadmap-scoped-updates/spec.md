## MODIFIED Requirements

### Requirement: An issue comment delivery runs the row that its text wakes
The roadmap consumer SHALL run the scoped update that `scoped_update_of` gives a trusted `issue_comment` delivery, on the lane of that row: the `implement` row when the comment body is the retry command, and the `refine` row otherwise. The `refine` update SHALL create the `roadmap-refine` unit of the item that the comment names and run no refine round in the Service. The delivery SHALL queue no whole round and write no due mark.

#### Scenario: A retry comment clears the stop and submits a Job
- **WHEN** a test delivers a signed trusted `implement: retry` comment for a Blocked issue that holds a Service stop
- **THEN** `scoped_update_of` gives the `implement` row, the stop clears through the retry rule, and the row submits one runner Job

#### Scenario: A trusted reply runs the refine row
- **WHEN** a test delivers a signed trusted comment that is not the retry command on an open issue
- **THEN** `scoped_update_of` gives the `refine` row, the update creates one `roadmap-refine` Workflow for that item number and calls no model, and no whole round is queued on any lane
