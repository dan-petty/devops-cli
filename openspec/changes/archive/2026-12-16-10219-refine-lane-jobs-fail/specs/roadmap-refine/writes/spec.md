## ADDED Requirements

### Requirement: Record the class of a failed refine job
A refine round that records a job failure SHALL record the class of that failure in `refine.failure_class` in the job record. A job failure that holds a form check SHALL record `form_check`.

#### Scenario: A form check fails after the model call
- **WHEN** a refine round gets a proposal that fails a form check and records the job failure
- **THEN** the job record holds `refine.failure_class` with the value `form_check`, and the result line holds `class=form_check`

### Requirement: Record none when the job failure has no form check
A refine round whose job failure holds no form check SHALL record `refine.failure_class` as `none` in the job record.

#### Scenario: A missing source stops the investigation
- **WHEN** a refine round ends in a job failure whose checks hold no form check, such as `missing_source`
- **THEN** the job record holds `refine.failure_class` with the value `none` and `refine.failed_check` with `missing_source`

### Requirement: Clear the job failure class on a successful round
A refine round that refines the item SHALL clear `refine.failure_class` from the job record.

#### Scenario: A later round succeeds
- **WHEN** a refine round refines an item whose job record holds `refine.failure_class`
- **THEN** the job record holds no `refine.failure_class`

### Requirement: Clear the job failure class on a failed model call
A refine round whose model call fails and records its failure marks SHALL clear `refine.failure_class` from the job record.

#### Scenario: A later round has a failed model call
- **WHEN** a refine round fails at its model call for an item whose job record holds `refine.failure_class`
- **THEN** the job record holds `refine.failed_class` with the model failure class and holds no `refine.failure_class`

## MODIFIED Requirements

### Requirement: A round whose model call worked clears the failed class
A round whose model call worked SHALL clear `refine.failed_at`, `refine.failed_step` and `refine.failed_class` from the job record, whether the round refined the item or ended in a job failure.

#### Scenario: A success after a timeout
- **WHEN** a round refines an item whose record holds the three keys
- **THEN** the record holds none of them

#### Scenario: A form check fails after a timeout
- **WHEN** a round gets a proposal that fails a form check for an item whose record holds the three keys
- **THEN** the record holds `refine.tries`, `refine.failure_class` `form_check`, and none of the three keys
