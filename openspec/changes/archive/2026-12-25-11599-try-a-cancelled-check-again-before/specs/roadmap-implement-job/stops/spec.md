## ADDED Requirements

### Requirement: A retry removes the cancel try of a cancelled check
`implement: retry` SHALL clear `implement.cancel_try` with `implement.stopped`, so that a person's retry gives the item its one cancel try again. A continuation of the Service and a clear at the merge of the plan SHALL keep `implement.cancel_try`.

#### Scenario: A retry clears the cancel try
- **WHEN** a trusted person comments `implement: retry` on an item whose record holds `implement.stopped` and `implement.cancel_try`
- **THEN** the job record holds neither `implement.stopped` nor `implement.cancel_try`

#### Scenario: A continuation keeps the cancel try
- **WHEN** the Service clears a stop of the kind `job` by the rule `continue`, and the record of the item holds `implement.cancel_try`
- **THEN** the job record keeps `implement.cancel_try`

#### Scenario: A clear at a merged plan keeps the cancel try
- **WHEN** the Service clears a stop at the plan pull request of an item because its plan merged, and the record holds `implement.cancel_try`
- **THEN** the job record keeps `implement.cancel_try`
