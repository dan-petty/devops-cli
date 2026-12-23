## MODIFIED Requirements

### Requirement: A trigger carries an optional subject
A trigger SHALL carry an optional subject, the number of the issue that its event is about. A batch SHALL hold the subjects of the triggers that it coalesces.

#### Scenario: Two triggers with subjects
- **WHEN** a lane of a repository gets a trigger with the subject 12 and a trigger with the subject 14 before its next round
- **THEN** the batch of the round holds the subjects 12 and 14

#### Scenario: A poll has no subject
- **WHEN** a lane gets only a poll trigger
- **THEN** the batch of the round holds no subject

### Requirement: Subject first round
A lane round MUST process the subjects of its `TriggerBatch` before its normal poll rows.

#### Scenario: Subject first
- **WHEN** A trigger puts subject 42 on an idle lane and `run_due_jobs` starts its round.
- **THEN** The round processes subject 42 before the poll rows and a fake clock records the start before the next poll interval.

## REMOVED Requirements

### Requirement: Batch key routing
**Reason**: No lane gets a webhook trigger since the Service stopped its lanes (#10978). A delivery creates a sweep, and the sweep runs the rows that declare its event (#11132).
**Migration**: `roadmap-sweep` holds the rule: "The router gives the event of a delivery to its sweep" and "A sweep runs the rows of its event first".

### Requirement: No unscoped lane wake
**Reason**: No lane gets a webhook trigger since the Service stopped its lanes (#10978). A delivery creates a sweep, and the sweep runs the rows that declare its event (#11132).
**Migration**: `roadmap-sweep` holds the rule: "The router gives the event of a delivery to its sweep" and "A sweep runs the rows of its event first".
