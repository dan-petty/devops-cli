## MODIFIED Requirements

### Requirement: The open frame is the marker and no status label is added
The change MUST NOT add a status label, and the status family SHALL keep its six values (ADR 0042).

#### Scenario: The workflow label invariant runs
- **WHEN** The invariant test of the workflow document compares the labels file with the workflow document and the code.
- **THEN** The labels file and the code hold the same six status labels, and the workflow document names each one.
