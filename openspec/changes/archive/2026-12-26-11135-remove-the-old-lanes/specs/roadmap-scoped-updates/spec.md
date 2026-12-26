## ADDED Requirements

### Requirement: A round gives the subjects of its batch to its rows
A round with a `TriggerBatch` SHALL run the row that the event of the batch makes due before the rows that only their interval makes due, and SHALL give each row the subjects of the batch: the numbers of the issues that the events are about.

#### Scenario: Subject first
- **WHEN** a batch of the event `issues` `labeled` holds the subject 42, the event makes the row `stage` due, and the interval of the row `metrics` ended
- **THEN** `run_due_jobs` runs `stage` and then `metrics`, each with the subject 42
