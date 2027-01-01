# Spec Delta

## MODIFIED Requirements

### Requirement: A Renovate pull request that stays red gets one issue
In mode `on` of `roadmap.renovate_repair.mode`, the row `watch` SHALL file one issue with a `fix(deps)` title for an open pull request of the Renovate App that is older than `roadmap.renovate_repair.wait_hours`, whose newest commit has a failed check or a failed commit status that GitHub shows to the App, and on which no check runs. The last failure SHALL be at least 60 minutes old. The row SHALL write nothing to the pull request or its branch.

#### Scenario: An update that is red after the wait
- **WHEN** a Renovate pull request is 7 hours old and its check failed 2 hours ago
- **THEN** the row files one issue that names the pull request, its branch and each failed check, and the next round files none

#### Scenario: A failed commit status
- **WHEN** the newest commit holds the failed commit status `renovate/artifacts`, and GitHub shows this status to the App
- **THEN** the issue names it

#### Scenario: An update that is not due
- **WHEN** the pull request is younger than the wait, a check still runs, a new run of the check passed, the failure is 59 minutes old or another account opened the pull request
- **THEN** the row files no issue

#### Scenario: The other modes
- **WHEN** the mode is `plan` or `off`
- **THEN** the row writes nothing, and in mode `plan` its log names each pull request that is due
