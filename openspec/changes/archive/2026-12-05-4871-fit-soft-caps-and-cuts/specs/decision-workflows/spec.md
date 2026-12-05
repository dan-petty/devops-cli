## ADDED Requirements

### Requirement: Outcome floor keeps the default
The fit SHALL keep a decision point at its default value when the point holds fewer than 30 labelled outcomes.

#### Scenario: Twenty-nine labelled outcomes
- **WHEN** A fixture holds 29 labelled outcomes for one decision point.
- **THEN** The fit writes the source as default for that point and changes no cut value.

### Requirement: Label floor keeps the default
The fit SHALL keep a decision point at its default value when one label of the point holds fewer than 10 outcomes.

#### Scenario: Nine outcomes in one label
- **WHEN** A fixture holds 40 labelled outcomes with 9 in the review label.
- **THEN** The fit writes the source as default for that point.

### Requirement: Held-out half keeps the default
The fit SHALL keep the default when the cut fitted on one fixed half misses the point's bar on the other half.

#### Scenario: Held-out half misses the bar
- **WHEN** A fixture fits a cut on the first half that misses the point's bar on the second half.
- **THEN** The fit keeps the default and writes the held-out result to the log.

### Requirement: Cap-stopped runs are censored
The soft-value fit SHALL count a run that a cap stopped as a right-censored observation in SurvfuncRight.

#### Scenario: One cap-stopped run
- **WHEN** A fixture holds passed runs and one run that a cap stopped at a lower value.
- **THEN** The fitted 0.95 soft value is not lower than the quantile of the passed runs alone.

### Requirement: Soft-value floor
The fit SHALL fit a soft value only when the window holds at least 59 runs for the signal.

#### Scenario: Fifty-eight runs
- **WHEN** A fixture holds 58 runs for one signal.
- **THEN** The fit writes the source as default for that signal.

### Requirement: Per-run clamp
A fitted value SHALL move at most 25% from its previous value in one run.

#### Scenario: A fit jump of 60%
- **WHEN** A fixture produces a fitted value 60% above the previous value.
- **THEN** The fit writes the previous value times 1.25 and writes a log line for the clamp.

### Requirement: Pinned value wins
A pinned setting MUST win over a fitted value.

#### Scenario: Pinned point
- **WHEN** A fixture pins a point and the fit produces a different value.
- **THEN** The fit writes the pinned value and writes the source as pinned to the log.

### Requirement: Wilson fix rate
The fit SHALL refit each per-code fix rate with a Wilson interval from proportion_confint.

#### Scenario: Twenty-two fixes in 25 attempts
- **WHEN** A fixture holds 22 fixes in 25 attempts for one code.
- **THEN** The fit writes the point 0.88 and the interval [0.70, 0.96].

### Requirement: Hard ceiling stays reviewed
The fit SHALL keep each hard ceiling at its reviewed repository value and only propose a new ceiling in the pull request.

#### Scenario: Soft value above the ceiling
- **WHEN** A fixture gives a soft value above the hard ceiling.
- **THEN** The fit output keeps the ceiling and the pull request body proposes the new ceiling.

### Requirement: No pull request under the hold
The fit SHALL open no pull request for a job that does not hold 80%.

#### Scenario: Job grade 70
- **WHEN** A fixture gives the job a grade of 70.
- **THEN** The fit opens no pull request and writes to the log that the job is under the hold.

### Requirement: Fit runs at the hold
The fit SHALL run for a job that holds 80% or more.

#### Scenario: Job grade 80
- **WHEN** A fixture gives the job a grade of 80 and 40 labelled outcomes that move one cut.
- **THEN** The fit writes one pull request with the new cut.

### Requirement: Rule resolver at the last value
The fit SHALL leave each point of a job that lost its hold at its last value and SHALL let its rule resolver answer.

#### Scenario: Hold lost between runs
- **WHEN** A fixture moves the job grade from 80 to 70 between two runs.
- **THEN** Each point of the job keeps its last value and the rule resolver answers for it.

### Requirement: One log line per signal
The fit SHALL write one log line per signal with its value, its source, n and the window.

#### Scenario: One signal
- **WHEN** The fit runs on a fixture with one signal.
- **THEN** The log line holds the value, the source fitted or default, n and the window.

### Requirement: Pull request holds the change
The fit MUST write each value change in a pull request and never on the default branch.

#### Scenario: One cut change
- **WHEN** The fit changes one cut on a fixture with a fake GitHub client.
- **THEN** The fake records one pull request and no push to the default branch.

### Requirement: Window widens when samples are few
The fit SHALL join decision and outcome lines over 14 days, and over 28 days when the 14-day window holds fewer than 30 labelled outcomes.

#### Scenario: Few outcomes in 14 days
- **WHEN** A fixture holds 20 labelled outcomes in 14 days and 40 in 28 days.
- **THEN** The fit uses the 28-day window and writes that window to the log.

### Requirement: One Wilson implementation
The weekly fit SHALL call wilson_interval from job_grade.py for each Wilson interval and MUST NOT define a second Wilson function.

#### Scenario: One Wilson implementation
- **WHEN** The change adds the weekly fit.
- **THEN** A source test finds the call to job_grade.wilson_interval and no second Wilson function.

### Requirement: Join of decision and outcome lines
The fit SHALL join the decision line and the outcome line of each attempt in the window.

#### Scenario: One attempt with both lines
- **WHEN** A fixture holds one decision line and one outcome line for the same attempt.
- **THEN** The fit counts one labelled outcome for that attempt.
