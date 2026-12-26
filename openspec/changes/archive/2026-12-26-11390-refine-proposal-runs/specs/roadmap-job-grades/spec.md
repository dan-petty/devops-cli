## ADDED Requirements

### Requirement: The split of refine by the number of proposal runs
With `--by branch_runs`, `devops roadmap eval grades` SHALL give, for each value of `branch_runs` in the result lines of refine, the attempts with `infra=false`, the successes, `p`, the Wilson 95% interval and the cost for each success. A refine line with no `branch_runs` SHALL count as a line of 1 run. The split SHALL NOT change the row of the workflow.

#### Scenario: Lines of 1 and of 2 runs
- **WHEN** the queries answer with refine lines of 2 runs, of 1 run and with no `branch_runs`
- **THEN** the report gives one row for 1 run, which includes the lines with no field, and one row for 2 runs, each with its interval and its cost
