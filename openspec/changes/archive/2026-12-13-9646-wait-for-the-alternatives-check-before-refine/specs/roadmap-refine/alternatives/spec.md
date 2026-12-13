## ADDED Requirements

### Requirement: A round waits for the check before it calls a model
Refine SHALL return the wait `alternatives` at the start of a round, with no read of the context and no model call, when the alternatives check is on for the repository and the job record of the item holds no recorded check, and SHALL write the event line of the wait once.

#### Scenario: An item with no check makes no model call
- **WHEN** Refine runs on an item that holds no recorded check while the alternatives check is on for the repository
- **THEN** the round makes no model call, the item keeps the step `alternatives`, and the next round selects no item for it

#### Scenario: A recorded check does not wait
- **WHEN** Refine runs on an item whose job record and body hold a check
- **THEN** the round proposes with the model as before

#### Scenario: A repository with the check off does not wait
- **WHEN** Refine runs on an item with no check in a private repository
- **THEN** the round proposes with the model as before

#### Scenario: A failed check keeps the wait until a verdict
- **WHEN** the check of an item failed and recorded no verdict
- **THEN** the item stays on the wait until the retry of the check records a verdict, and the next round after it proposes with the model

#### Scenario: A second run on the wait posts no comment
- **WHEN** Refine runs on an item whose record already holds the step `alternatives`
- **THEN** the round makes no model call and posts no second comment
