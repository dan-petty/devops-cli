## MODIFIED Requirements

### Requirement: A failed model call records its class and waits
When the model call of an item fails, refine SHALL record `refine.failed_at`, `refine.failed_step` (`judge` for a review failure, else `investigate`) and `refine.failed_class` in the job record, in the same marks write as the failed body hash when the item's text caused the failure. A review failure SHALL NOT mark the body as at fault, and a placeholder failure SHALL record nothing. A round without `--item` SHALL leave the item out until `refine.failed_at` plus its wait.

#### Scenario: A timeout
- **WHEN** the gateway answers an item with a timeout
- **THEN** the job record holds the time, the step `investigate` and the class `provider`, it holds no failed body hash, and one marks write made them

#### Scenario: The wait has not passed
- **WHEN** the next round runs 59 minutes after a `provider` failure of a P2 item
- **THEN** it sends no request for the item, lists it as waiting with the step `retry`, and refines the other items

#### Scenario: The wait has passed
- **WHEN** the next round runs 1 hour after a `provider` failure of a P2 item
- **THEN** the round takes the item again

#### Scenario: The short wait of a P0 item
- **WHEN** the gateway answers a P0 item with a timeout, and the next round runs 4 minutes later and then 5 minutes later
- **THEN** the first round sends no request for the item and the second takes it again

#### Scenario: A reply that never validates
- **WHEN** a reply never validates, and the round runs 5 hours 59 minutes later and then 6 hours later
- **THEN** the job record holds the class `parser` and the failed body hash from one write, the first round sends no request, and the second takes the item

#### Scenario: A record with no usable class
- **WHEN** the job record holds `refine.failed_at` and no class, or a class that is no failure class, or a class with no wait
- **THEN** the item waits as `ci_infra`, and a time that is no time holds the item for no time

#### Scenario: A person overrules the wait
- **WHEN** a person runs refine with `--item` for an item that waits
- **THEN** the round refines the item

#### Scenario: A body edit
- **WHEN** a person edits the body of an item after a failure that its text caused
- **THEN** the next round takes the item

#### Scenario: The second failure on the same body
- **WHEN** a second reply on the same body never validates
- **THEN** the item waits on a body edit and the three keys are cleared

#### Scenario: A refused or spent provider key
- **WHEN** the provider refuses the key of the model call of a P2 item, or answers that the account has too few credits
- **THEN** the job record holds the time, the step and the class `provider` or `spend_limit`, the unit ends with the error of the credentials, and the next round sends no request for the item until 1 hour later
- **AND** the failure changes no `refine.tries`, no Status, no label and no comment
