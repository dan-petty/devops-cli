## ADDED Requirements

### Requirement: Batch key routing
The Service SHALL route a webhook trigger to the lanes whose `batch_keys` declare its source, event and action.

#### Scenario: Ready label route
- **WHEN** A signed `issues.labeled` delivery with label `status/ready` arrives for a managed repository.
- **THEN** The handler enqueues each lane whose batch keys declare the `issues` `labeled` key and enqueues no other lane.

### Requirement: No unscoped lane wake
A non-scoped issue delivery MUST NOT enqueue a trigger with `lane=None`.

#### Scenario: Issue closed
- **WHEN** A signed `issues.closed` delivery arrives for a managed repository.
- **THEN** Every `enqueue_trigger` call names a lane from the batch-key route and no call has `lane=None`.

### Requirement: Subject first round
A lane round MUST process the subjects of its `TriggerBatch` before its normal poll rows.

#### Scenario: Subject first
- **WHEN** A routed delivery puts subject 42 on an idle lane and `run_due_jobs` starts its round.
- **THEN** The round processes subject 42 before the poll rows and a fake clock records the start before the next poll interval.
