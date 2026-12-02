## MODIFIED Requirements

### Requirement: A failed item is recorded in its job record
When the plan or a write of an item fails, the job SHALL record the time (`stage.failed_at`), the class of the error (`stage.failed_error`) and the reason of the failure (`stage.failed_detail`) in the job record of the item. The reason SHALL hold the finish reason and the output token count of a reply that the output token limit cut. A run that stages the item or stops it on the budget SHALL clear all three keys.

#### Scenario: A failure is recorded
- **WHEN** the model call fails for an item with the error class `AIClientError`
- **THEN** the job record of the item holds the time of the round and `AIClientError`

#### Scenario: A reply cut by the output token limit is recorded
- **WHEN** a stage plan run ends with the finish reason `length` and an output token count
- **THEN** the job record of the item holds `length` and that output token count under `stage.failed_detail`

#### Scenario: The item is staged
- **WHEN** a run stages an item whose job record holds a failure
- **THEN** the job record of the item holds none of the three keys afterwards
