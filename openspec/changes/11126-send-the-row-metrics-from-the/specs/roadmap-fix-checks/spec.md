## MODIFIED Requirements

### Requirement: The watch row reports each ended fix Job once
The watch row SHALL read the result line of each ended fix Job once and write it in the Job annotation `roadmap.devops-cli/outcome`. It SHALL log it as the result line of the job `fix_checks`, but not for a dry run. A Job with no result line SHALL have the outcome `deadline` when its deadline ended it, `error` when its command exited 1, and else `none`.

#### Scenario: An ended Job is reported once
- **WHEN** a fix Job ends with the result line `stopped` and the watch row runs twice
- **THEN** the first round logs and counts `stopped` and writes the annotation, and the second round reports nothing

#### Scenario: A dry run writes no result line and is counted
- **WHEN** a fix Job of mode `plan` ends with the result line `planned` and the watch row runs twice
- **THEN** the first round writes no `roadmap job result:` line, adds 1 to `devops_cli_service_fix_checks_jobs_total` with `result="planned"` and writes the annotation `planned`, and the second round reports nothing

#### Scenario: A Job with no result line fires the alert
- **WHEN** `promtool test rules` evaluates `devops_cli_service_fix_checks_jobs_total{job="roadmap-sweep"}` with the result `none`, `error` or `deadline` that grows in the last hour
- **THEN** `RoadmapFixChecksJobWithoutResult` fires for the repository

#### Scenario: A series of the Service does not fire it
- **WHEN** `promtool test rules` evaluates the same series with `job="roadmap-service"`
- **THEN** no alert counts it

#### Scenario: A Job that its deadline ended is deadline
- **WHEN** a fix Job ends with the condition reason `DeadlineExceeded` and no result line
- **THEN** the round reports and counts the outcome `deadline`

#### Scenario: The sweep pod primes the counter
- **WHEN** the sweep pod runs the row `fix_checks` for `example/app`
- **THEN** it primes each `repo` and `result` label set of `devops_cli_service_fix_checks_jobs_total` with `prime_counter` before its first count, and sends each count with `emit`
