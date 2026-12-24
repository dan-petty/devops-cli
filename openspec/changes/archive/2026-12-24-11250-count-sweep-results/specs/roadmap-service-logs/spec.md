## ADDED Requirements

### Requirement: A pod command writes each result line to stderr one time
A `devops roadmap` command that a pod runs SHALL write each result line that it logs to its stderr one time, because the job grades read only the container logs. This SHALL include the lines of the rows that `devops roadmap sweep` runs in its own process, and the lines of `devops roadmap brain daily`.

#### Scenario: A sweep row reports a result
- **WHEN** `devops roadmap sweep --skip-if-paused` runs a row in its own process and the row logs a result line
- **THEN** the stderr of the command holds that result line one time as a JSON line

#### Scenario: The daily brain run reports a result
- **WHEN** `devops roadmap brain daily` runs for two repositories
- **THEN** the stderr of the command holds one `brain_daily` result line for each repository

#### Scenario: A test runs a command that writes no line to stderr
- **WHEN** a test runs a command through the shared `cli` fixture with `--job-item`, `--phase` or `--skip-if-paused`, and the command logs a result line that is not on its stderr one time
- **THEN** the fixture fails the test
