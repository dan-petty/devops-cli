## MODIFIED Requirements

### Requirement: A Job pod writes the verified links of the reference step
In mode `plan`, `job_lines_to_stderr` SHALL write each verified link of the reference step to stderr as one JSON line. The line is `The reference step of #<n> verified <url> (<provider>, mode plan: not written) for the query: <query>.` on the logger `devops_cli.roadmap.references.links`. A documentation link has no query part. No other `INFO` record of the step SHALL reach stderr, because they hold the path of a file of another repository.

#### Scenario: The step verifies a permalink inside a Job pod
- **WHEN** the reference step runs in mode `plan` inside `job_lines_to_stderr` and verifies one permalink
- **THEN** stderr holds one JSON line with the level `INFO`, the logger `devops_cli.roadmap.references.links`, and a `message` that holds the URL of the permalink, `mode plan: not written` and the query that found the permalink

#### Scenario: A hit whose path the head commit does not hold
- **WHEN** the same run drops a hit because the head commit does not hold its path
- **THEN** stderr holds no line with that path

#### Scenario: The alternatives pod after the release
- **WHEN** an agent runs the query `{namespace="devops"} |= "The reference step of"` in Loki after an alternatives pod of the new release ended
- **THEN** the query returns the lines of that pod, one for each verified link that its result line counts in `references=`
