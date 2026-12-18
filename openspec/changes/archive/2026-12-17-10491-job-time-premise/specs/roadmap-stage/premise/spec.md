## ADDED Requirements

### Requirement: A CI job-time limit names a job
The stage job SHALL read a CI job-time limit only from a sentence that holds the check name in a code span, then the word "job", then "under" and a number of seconds.

#### Scenario: A limit that states no job
- **WHEN** the body states that `NodeRebooted` stays true while node uptime is under 1800 seconds
- **THEN** the parse returns no limit and the stage job makes no job-time read

## MODIFIED Requirements

### Requirement: The stage job checks a stated CI job-time limit
In its phase `prepare`, before the phase `agent`, the stage job SHALL read the CI check name and the duration limit that the item body states, compare the limit with the mean of the check's last 20 runs on the default branch, and return the item to New with the evidence when the mean is over the limit. A mean equal to the limit SHALL pass. An item that states no limit SHALL make no job-time read.

#### Scenario: The body states a limit
- **WHEN** the body states that the `Tests & Coverage` average job duration stays under 300 s
- **THEN** the parse returns the check `Tests & Coverage` and the limit 300 s

#### Scenario: The mean is over the limit
- **WHEN** the stated limit is 300 s and the last 20 runs average 328 s
- **THEN** the check reports the check, the mean, the sample size and the limit, and the item returns to New with no branch and no agent run

#### Scenario: The mean equals the limit
- **WHEN** the stated limit is 300 s and the mean is 300 s
- **THEN** the check reports no failure and the stage job stages the item

#### Scenario: The read fails twice
- **WHEN** the job-time read fails twice
- **THEN** the item stays Ready with the `ci_infra` failure and the job creates no branch and runs no agent
