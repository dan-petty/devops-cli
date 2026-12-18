## ADDED Requirements

### Requirement: A repository with no CI workflow has no job-time check
When the repository of an item has no workflow `ci.yml`, the stage job SHALL stage the item as one whose limit it cannot check, and SHALL record no infrastructure failure.

#### Scenario: A repository with no `ci.yml`
- **WHEN** the body of an item states a job-time limit and GitHub answers 404 for the runs of `ci.yml`
- **THEN** the item stays Ready and the job continues to the phase `agent`
