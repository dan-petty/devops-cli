## ADDED Requirements

### Requirement: The evidence links the run that judged the head commit
The `devops pr evidence` command SHALL give the `Fail-to-pass run` line with the link of the passed `Fail-to-Pass Check` run of the head commit when a newer skipped run of that check exists. A newer failed, cancelled or pending run of that check SHALL still hide the passed run.

#### Scenario: A body edit skips the fail-to-pass check after a passed replay
- **WHEN** the head commit of a defect pull request holds a passed run of Fail-to-Pass Check and a newer skipped run of it
- **THEN** the comment holds the line Fail-to-pass run with the link of the passed run and no line Skipped check: Fail-to-Pass Check

#### Scenario: A newer failed run hides the passed run
- **WHEN** the head commit of a defect pull request holds a passed run of Fail-to-Pass Check and a newer failed run of it
- **THEN** the comment holds no Fail-to-pass run line and its table lists the failed run
