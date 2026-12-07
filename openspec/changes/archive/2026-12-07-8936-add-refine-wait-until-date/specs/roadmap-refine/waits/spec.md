# Delta Specification: roadmap-refine/waits (#8936)

## ADDED Requirements

### Requirement: Date-based waits end at wait_until without asking a person
When a proposal sets `wait_until` (`AwareDatetime`, refusing naive timestamps) after the round time with no open question, split, blocker, or cycle, refine SHALL record `NextStep.DATE` (`date`) and `refine.wait_until`, keep `suspected_block` while `wait_until` is future, post no owner question, end `_still_waiting` at `refine.wait_until` without reading comments, wake `due_jobs` at `refine.wait_until`, show the date in `explain`, and omit it from person waits in `inbox`.

#### Scenario: Proposal with future wait_until becomes a date wait
- **WHEN** `check_ready` and `next_step_of` evaluate a proposal with `suspected_block` and `wait_until` 1 day after the round time and no open question, blocker, split, or cycle
- **THEN** `check_ready` returns `False`, `next_step_of` returns `NextStep.DATE` with the end time, and `owner_question_of` returns `None`

#### Scenario: Date wait ends at deadline without reading comments or calling a model
- **WHEN** `_still_waiting` checks an item holding `refine.next_step` equal to `date` and `refine.wait_until`
- **THEN** `_still_waiting` keeps the wait 1 second before `refine.wait_until` and returns `None` at `refine.wait_until` without calling the comment reader or model client

#### Scenario: Naive wait_until rejected and explain/inbox/due_jobs reflect wait_until
- **WHEN** `RefinementProposal` validates a naive `wait_until` datetime, or `due_jobs`, `explain_item`, and `read_inbox` inspect an item in a `date` wait
- **THEN** `RefinementProposal` raises `ValidationError`, `due_jobs` excludes `Job.REFINE` 1 second before `refine.wait_until` and includes it at `refine.wait_until`, `explain` prints the end time, and `inbox` does not list the item as a person wait
