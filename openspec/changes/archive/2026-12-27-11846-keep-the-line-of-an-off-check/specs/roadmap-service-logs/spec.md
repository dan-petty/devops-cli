## ADDED Requirements

### Requirement: A line that a document names leaves the pod of a sweep
A row of `devops roadmap sweep` SHALL write these lines with `log_job_line`, so that stderr and the exported records hold them with their repository: the reason why the alternatives check is off, each branch that the row `open` would open in the mode `plan`, and each implement Job that left its item out. A round SHALL write each of these lines one time for its repository, branch or Job. The minimum level of the other loggers SHALL stay `WARNING`.

#### Scenario: The alternatives check of a private repository is off
- **WHEN** `devops roadmap sweep` runs the row `alternatives` for a private repository, and runs again before the row is due
- **THEN** stderr and the exported records hold one line that starts with `The alternatives check of example-org/app is off:`, with the reason and with `repo` equal to `example-org/app`

#### Scenario: The row open runs in the mode plan
- **WHEN** a round of the row `open` in the mode `plan` finds one pushed branch with no pull request
- **THEN** stderr holds one JSON line with the item, the branch and the head, and the round sends no write to GitHub

#### Scenario: An implement Job left its item out
- **WHEN** the implement round reports a Job whose result is `skipped`
- **THEN** stderr holds one JSON line with the Job, the item and the count of such Jobs in a row

#### Scenario: The alert row leads to the reason
- **WHEN** a live check runs the query of the row `RoadmapServiceAlternativesNotSearching` of `docs/CLUSTER.md` in the Loki of the cluster for a repository with the check off
- **THEN** it finds the line with the reason for each round of the row in the time range
