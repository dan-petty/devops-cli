# Spec Delta

## ADDED Requirements

### Requirement: The quality line warns for a job below 60
The line "Evals & quality" of the review page SHALL have the state "Warn" when a job has the grade `<60`, and it SHALL name such a job before each other job. When no job has a grade, the line SHALL NOT be "OK", and it SHALL say if each job had too few attempts or if there is no reading of the grades. A job with too few attempts SHALL NOT change the state when another job has a grade.

#### Scenario: The fourth job is below 60
- **WHEN** the grades of a week are 90, 90, 90 and `<60`
- **THEN** the line has the state "Warn", and the first job that it names is the one with `<60`

#### Scenario: Each job has too few attempts
- **WHEN** each job has the grade "too few", and the week has a signal-loop coverage
- **THEN** the line has the state "Not known" and says that no job had enough attempts for a grade

#### Scenario: The grades have no reading
- **WHEN** the review has no job grades, and one intervention is better
- **THEN** the line has the state "Not known" and says that there is no reading of the job grades

#### Scenario: Good tool calls and no self-improvement data
- **WHEN** the review has no self-improvement data, and 95 % of the tool calls succeeded
- **THEN** the line has the state "Not known", names the success rate, and says that it has no grade history
