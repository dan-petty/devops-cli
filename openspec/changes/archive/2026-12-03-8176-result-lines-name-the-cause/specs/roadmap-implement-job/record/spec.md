## MODIFIED Requirements

### Requirement: Consecutive-failure gauge
The roadmap Service SHALL expose `devops_cli_service_implement_consecutive_failures` with the labels `repo` and `class`, and the gauge SHALL hold the number of failures in a row of that class. A failure SHALL be a stop, or a Job that failed with no result on an item that the round does not stop.

#### Scenario: A stop increments its class gauge
- **WHEN** A reported stop has class `tests` and the gauge for `tests` is 1.
- **THEN** The gauge `devops_cli_service_implement_consecutive_failures{repo="owner/repo",class="tests"}` becomes 2.

#### Scenario: A failed Job with no result of a closed item increments its class gauge
- **WHEN** A reported Job failed with no result, its item is closed, the class of its end is `oom`, and the gauge for `oom` is 0.
- **THEN** The gauge `devops_cli_service_implement_consecutive_failures{repo="owner/repo",class="oom"}` becomes 1.
