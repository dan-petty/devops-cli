## MODIFIED Requirements

### Requirement: The watch row reports each ended fix Job once
The watch row SHALL read the result line of each ended fix Job once, count it in `devops_cli_service_fix_checks_jobs_total`, and write it in the Job annotation `roadmap.devops-cli/outcome`. It SHALL log it as the result line of the job `fix_checks`, but not for a dry run. A Job with no result line SHALL have the outcome `deadline` when its deadline ended it, `error` when its command exited 1, and else `none`. The alert `RoadmapFixChecksJobWithoutResult` SHALL fire for each of the three.

#### Scenario: An ended Job is reported once
- **WHEN** a fix Job ends with the result line `stopped` and the watch row runs twice
- **THEN** the first round logs and counts `stopped` and writes the annotation, and the second round reports nothing

#### Scenario: A dry run writes no result line and is counted
- **WHEN** a fix Job of mode `plan` ends with the result line `planned` and the watch row runs twice
- **THEN** the first round writes no `roadmap job result:` line, adds 1 to `devops_cli_service_fix_checks_jobs_total` with `result="planned"` and writes the annotation `planned`, and the second round reports nothing

#### Scenario: A Job with no result line fires the alert
- **WHEN** the counter of the result `none`, `error` or `deadline` grows in the last hour
- **THEN** `RoadmapFixChecksJobWithoutResult` fires for the repository

#### Scenario: A Job that its deadline ended is deadline
- **WHEN** a fix Job ends with the condition reason `DeadlineExceeded` and no result line
- **THEN** the round reports and counts the outcome `deadline`
