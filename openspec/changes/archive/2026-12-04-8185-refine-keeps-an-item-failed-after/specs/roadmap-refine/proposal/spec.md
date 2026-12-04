## MODIFIED Requirements

### Requirement: A job failure at the try limit waits on a body edit
When the count of tries reaches `CONST_ROADMAP_REFINE_MAX_TRIES`, refine SHALL record the next step `failed`, and a round SHALL send no model request for the item until a person edits its body or rules older than `CONST_ROADMAP_REFINE_RULES_SINCE` set that step. A failed record with no version SHALL count as older, and its new round SHALL count its tries from 1. A round that records a job failure SHALL record the constant as `refine.rules`.

#### Scenario: The limit is reached
- **WHEN** a proposal fails the same form check on the third round and the limit is 3
- **THEN** `refine.next_step` is `failed`, `refine.tries` is `3`, and the next round sends no model request for the item

#### Scenario: A body edit
- **WHEN** a person edits the body of an item whose next step is `failed`
- **THEN** the next round selects the item, and its count of tries starts at 1

#### Scenario: A failed record of the older rules
- **WHEN** an item holds `refine.next_step` `failed`, `refine.tries` `3`, no `refine.rules` and an unchanged body
- **THEN** the next round refines the item, and its first new failure records `refine.tries` `1`

#### Scenario: A failed record of the present rules
- **WHEN** an item holds `refine.next_step` `failed` and `refine.rules` equal to `CONST_ROADMAP_REFINE_RULES_SINCE`
- **THEN** the next round sends no model request for the item, and the item waits for a body edit

#### Scenario: Three new failures after the new round
- **WHEN** the new round of an item whose `failed` step the older rules set fails 3 times
- **THEN** the third failure records `refine.next_step` `failed` with `refine.rules` at the constant, and the round after it sends no model request for the item

#### Scenario: A failed form check
- **WHEN** a round records the job failure of the form check `acceptance_criteria`
- **THEN** the job record holds `refine.rules` equal to `CONST_ROADMAP_REFINE_RULES_SINCE`
