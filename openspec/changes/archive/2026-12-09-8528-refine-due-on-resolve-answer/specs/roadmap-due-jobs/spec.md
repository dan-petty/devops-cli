## ADDED Requirements

### Requirement: Refine is due on a changed resolve answer
`due_jobs` SHALL name `Job.REFINE` for an open item that is no tracker, has the Status New or Ready and is in the phases New, Judged, Researched or Ready, when `resolve.answers_hash` differs from `refine.resolve_answers_hash`. It SHALL name no refine for an item that holds no `resolve.answers_hash`, for an equal pair of hashes for an item of another Status, and for an item that a skip condition holds. It SHALL write no due mark.

#### Scenario: A Ready item with a changed answer
- **WHEN** a Ready item holds `resolve.answers_hash` that differs from `refine.resolve_answers_hash`, and its body and alternatives marks are current
- **THEN** `due_jobs` returns `Job.REFINE`

#### Scenario: Equal hashes
- **WHEN** the item holds equal `resolve.answers_hash` and `refine.resolve_answers_hash`
- **THEN** `due_jobs` does not return `Job.REFINE`

#### Scenario: A person cause holds the item
- **WHEN** the item holds `refine.next_step` of `person` and a changed `resolve.answers_hash`
- **THEN** `due_jobs` returns an empty set
