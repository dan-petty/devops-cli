## ADDED Requirements

### Requirement: Refused green draft gets a reason comment
When the watch row refuses to mark a plan draft ready, it SHALL post one marked comment that holds the `draft_readiness` answer, its reason, and the next step.

#### Scenario: Refused green draft posts a marked reason comment
- **WHEN** a plan draft has passing checks and `draft_readiness` returns an answer other than `READY`
- **THEN** the row posts one comment with the marker `<!-- devops roadmap draft_readiness -->` holding the answer, reason, and a next-step line

### Requirement: Second round on the same head stays silent
The watch row MUST post no second reason comment for a head that it already judged.

#### Scenario: Second round on the same head posts no comment
- **WHEN** the row runs again on the same head and `entry.ready_head` already holds that head
- **THEN** the row posts no draft-readiness comment for that head

### Requirement: New refused head replaces the comment
The watch row SHALL replace the reason comment when a new head of the same draft is refused.

#### Scenario: New refused head replaces the comment
- **WHEN** a new head of the same draft gets a `draft_readiness` answer other than `READY`
- **THEN** the row updates the existing marked comment to the new answer, reason, and next step and adds no second marked comment

### Requirement: Ready draft gets no reason comment
The watch row MUST post no draft-readiness comment when `draft_readiness` answers `READY`.

#### Scenario: Ready draft posts no reason comment
- **WHEN** a plan draft has passing checks and `draft_readiness` returns `READY`
- **THEN** the row marks the draft ready and posts no draft-readiness comment
