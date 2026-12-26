## ADDED Requirements

### Requirement: Explain names the hold of the implement lane
For an open item, the command SHALL print one line with the start time and the cause of the hold when the implement lane of the repository is held. It SHALL print no such line when the lane is not held, or when `roadmap.state.url` names no store. The hold SHALL NOT change the verdict of a job.

#### Scenario: A held lane
- **WHEN** the implement lane of the repository is held since 2026-12-14T02:00:00Z and `explain` runs on an open item
- **THEN** the report holds the line `Implement lane of the repository: held since 2026-12-14T02:00:00Z, cause job_start_failed.`, and the verdict of the implement job is the verdict of a lane that is not held

#### Scenario: A lane that is not held
- **WHEN** the implement lane of the repository is not held
- **THEN** the report holds no line of a hold
