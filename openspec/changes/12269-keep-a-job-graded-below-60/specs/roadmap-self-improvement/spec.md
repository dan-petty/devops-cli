## ADDED Requirements

### Requirement: The efficiency rows keep only a job graded 80 or better
The project review SHALL add a job to the efficiency rows (`Efficiency at job grade 80 or better`) only when its grade is a number of `_EFFICIENCY_MIN_GRADE` (80) or more. The grade rows and the failure-mode rows SHALL keep every workflow.

#### Scenario: A job graded below 60 has no efficiency row
- **WHEN** the project review collects its rows from a grade report that holds a job whose grade is `<60`
- **THEN** the efficiency rows hold no entry for that job, and its grade row is present

#### Scenario: A job graded too few has no efficiency row
- **WHEN** the project review collects its rows from a grade report that holds a job whose grade is `too few`
- **THEN** the efficiency rows hold no entry for that job

#### Scenario: A job graded 80, 90 or 100 has an efficiency row
- **WHEN** the project review collects its rows from a grade report that holds jobs graded `80`, `90` and `100`
- **THEN** the efficiency rows hold one entry for each of those jobs
