## ADDED Requirements

### Requirement: The effort on the stage and implement result line
Each `stage` and `implement` result line SHALL carry `effort=` with `low`, `medium`, `high` or `none` immediately after `first_pass=`, taken from the item's `effort/*` label at the attempt.

#### Scenario: A low-effort item and an item with no effort label
- **WHEN** a `stage` or `implement` attempt of an item that holds `effort/low` and an attempt of an item with no `effort/*` label log their result lines
- **THEN** the lines hold `effort=low` and `effort=none` immediately after `first_pass=`

### Requirement: The effort split of the report
With `--by effort`, `devops roadmap eval grades` SHALL group the attempts of each workflow and repository by the `effort=` field of its result lines, count a line with no `effort=` field as `none`, and add an `efforts` list to each workflow row of the JSON report.

#### Scenario: A line from before the field
- **WHEN** the effort query answers with one stage line that holds `effort=high` and one stage line of the same job and repository with no `effort=` field
- **THEN** the report gives 1 `high` attempt and 1 `none` attempt, and the JSON row holds both in its `efforts` list

### Requirement: Attempts, successes and the Wilson interval for each effort
The `--by effort` report SHALL give, for each workflow, repository and effort with a line, the attempts with `infra=false`, the successes, `p` and the Wilson 95% interval of `p`.

#### Scenario: 4 successes in 5 low-effort attempts
- **WHEN** the report splits a stage row of 4 successes in 5 `low` attempts and 1 success in 2 `high` attempts
- **THEN** the `low` row gives 5 attempts, 4 successes, a `p` of 0.8 and a Wilson 95% interval that holds 0.8, and the `high` row gives 2 attempts and 1 success

### Requirement: The flag adds the effort query and the table
`devops roadmap eval grades` SHALL add the effort query to its plan and print the effort table only when `--by effort` is set.

#### Scenario: The dry run with and without the flag
- **WHEN** a person runs `devops roadmap eval grades --dry-run` and `devops roadmap eval grades --by effort --dry-run`
- **THEN** the second plan holds one more query that groups the counts by `effort`, and the first plan holds no effort query and prints no effort table

### Requirement: The split changes no job grade
The `--by effort` split SHALL NOT change the grade, the attempts or the ratio of the workflow row.

#### Scenario: A graded row split by effort
- **WHEN** the report splits a row of 30 attempts with 24 successes by effort
- **THEN** the row keeps its grade, 30 attempts and a `p` of 0.8, and each effort row carries its own attempts and successes
