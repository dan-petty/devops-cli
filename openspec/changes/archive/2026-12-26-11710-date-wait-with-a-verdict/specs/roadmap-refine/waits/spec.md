## ADDED Requirements

### Requirement: A verdict does not end a date wait
`due_jobs` SHALL leave out `Job.REFINE` until `refine.wait_until` for an item in a `date` wait, with or without `alternatives.verdict` in its record. An edit of the item text outside the marker blocks SHALL end the wait.

#### Scenario: An item in a date wait has a verdict
- **WHEN** `due_jobs` reads a New item that holds `refine.next_step` equal to `date`, a future `refine.wait_until`, the hash of its present text in `refine.body_hash`, and `alternatives.verdict` equal to `none`
- **THEN** the result does not contain `Job.REFINE`, and it contains `Job.REFINE` at `refine.wait_until`
