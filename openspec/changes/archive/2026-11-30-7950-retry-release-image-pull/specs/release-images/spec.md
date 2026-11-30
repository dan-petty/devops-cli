## ADDED Requirements

### Requirement: Verify pulls the digest again after a failed pull
The `Verify` job SHALL run the pull of the pushed digest at most 3 times, and SHALL fail when the third pull fails.

#### Scenario: A dropped connection
- **WHEN** the first pull fails and the second pull passes
- **THEN** the job goes on to the smoke test of the image

#### Scenario: A lasting fault
- **WHEN** 3 pulls fail
- **THEN** the step exits 1
