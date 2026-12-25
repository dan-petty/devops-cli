## MODIFIED Requirements

### Requirement: Tracker items ignore refine and owner person causes
`has_person_cause` SHALL return false for refine wait keys and open owner questions when `Item.is_tracker` is true.

#### Scenario: Tracker with refine or owner wait keys has no person cause
- **WHEN** a tracker item (`type/epic` or `sub_issues > 0`) holds `refine.next_step` in `("person", "split", "failed")`, matching `refine.returned_body_hash`, `refine.alternatives_asked`, `refine.blocked_by`, or unanswered `owner_question.hash`
- **THEN** `has_person_cause(item)` returns false

#### Scenario: Non-tracker item preserves person cause detection
- **WHEN** a New non-tracker item holds the same refine or owner wait keys
- **THEN** `has_person_cause(item)` returns true

## ADDED Requirements

### Requirement: The alternatives key is a person cause only until refine is done
`has_person_cause` SHALL count `refine.alternatives_asked` only while the item is New, or has no status, and `refine.next_step` is not `ready` (#11316).

#### Scenario: New item with the key
- **WHEN** a New item holds `refine.alternatives_asked` and refine did not end with the next step `ready`
- **THEN** `has_person_cause(item)` returns true

#### Scenario: Ready item with the key
- **WHEN** a Ready item holds `refine.alternatives_asked` and no other person cause
- **THEN** `has_person_cause(item)` returns false, `due_jobs(item)` holds `stage`, and `is_stalled(item)` returns true after the stall limit
