## MODIFIED Requirements

### Requirement: A release environment that is not ready is an agent step
With the release flow, row 6 SHALL seal the release key only into an environment whose custom branch policies are exactly `main` of type `branch`. Else, and with no such environment, row 6 SHALL be `person`, SHALL write nothing, SHALL name the fault and SHALL give the agent step that applies the OpenTofu root, with its command, limit and review. A plan that also runs row 5 SHALL leave row 6 `pending` for an absent environment of the baseline.

#### Scenario: A repository with no release environment
- **WHEN** GitHub has no environment `release` and `--confirm --only 6` runs
- **THEN** row 6 is `person`, its agent step names `devops tf converge`, and the run seals no secret

#### Scenario: An environment that another branch can deploy to
- **WHEN** `release` has no deployment branch policy or one that is not exactly `main`, and `--confirm --only 6 --rotate-release-key` runs
- **THEN** row 6 is `person`, its reason says that the environment does not limit deployment to `main`, and the run seals no secret

#### Scenario: The write of row 5 fails
- **WHEN** the rendered file holds `environments`, `release` limits no branch and GitHub refuses the write of row 5 in a `--confirm` run
- **THEN** row 5 is `failed`, row 6 is `person`, and the run seals no secret

#### Scenario: A plan of a new repository
- **WHEN** the rendered file holds `environments`, GitHub has no environment `release` and `--plan` runs rows 5 and 6
- **THEN** row 6 is `pending` and names the secret that a confirm seals
