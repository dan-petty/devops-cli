# roadmap-model-trials Specification

## Purpose

Configure, route, record, and statistically evaluate `share` and `shadow` model-tier trials for roadmap workflows without mutating configured task settings (`#5177`).

## Requirements

### Requirement: Model trial settings
The settings MUST accept a list of model trials under `roadmap.model_trials`; each trial MUST name `task`, `candidate`, `mode`, `share`, `min_attempts`, `max_days` and `reason`; and the default list MUST be empty.

#### Scenario: One share trial is loaded and the default list is empty
- **WHEN** A test builds the settings with `roadmap.model_trials` set to one trial with `mode = share`, `share = 0.2` and `min_attempts = 30`, and builds the settings with no such key.
- **THEN** The first settings hold one trial with `mode = share`, `share = 0.2` and `min_attempts = 30`, and the second settings hold no trial.

### Requirement: Stable share routing
`get_task_model` SHALL return the candidate model for the share of the items that the trial names, and the same item MUST go to the same side on each call.

#### Scenario: Share 0.2 over 1,000 items
- **WHEN** A test calls `get_task_model` for each item number of a fixed list of 1,000 numbers with a `share` trial of `share = 0.2`, in two runs.
- **THEN** Between 15% and 25% of the calls return the candidate model, and both runs return the candidate model for the same item numbers.

### Requirement: Shadow records both answers
In `shadow` mode the job SHALL send the same request to the candidate and MUST record both answers, and only the answer of the current model SHALL act.

#### Scenario: A shadow trial at a decision point
- **WHEN** A test runs a decision point with a `shadow` trial of a candidate model.
- **THEN** The result line holds the band of the current model and the band of the candidate, and the job applies the band of the current model.

### Requirement: The trial changes no setting
A trial SHALL NOT change the model that the task configuration sets.

#### Scenario: A routed attempt leaves the settings alone
- **WHEN** A test routes an item to the candidate through a `share` trial and the step writes its result line.
- **THEN** The model of the task in the loaded settings is the model of the settings source, and no settings file changed.

### Requirement: Revert on a worse candidate
The decision rule MUST return `revert` and MUST end the trial at once when the candidate is worse with `p < 0.05`.

#### Scenario: The candidate is worse with `p < 0.05`
- **WHEN** A fixture gives each side at least `min_attempts` attempts and the two-proportion test returns `p < 0.05` against the candidate.
- **THEN** The rule returns `revert`, and the trial record holds `trial=<name>` and `outcome=revert`.

### Requirement: Revert on a window with no success
The decision rule MUST end a trial at once when the candidate has 5 or more attempts and no success inside 6 hours.

#### Scenario: Five attempts with no success inside 6 hours
- **WHEN** A fixture gives the candidate 5 attempts with 0 successes inside 6 hours.
- **THEN** The rule returns `revert` and the trial ends.

### Requirement: Move only when the grade holds
The decision rule SHALL return `move` only when the candidate holds the current grade and, for a `local` candidate, its cost or seconds for each success is not worse by more than 25%.

#### Scenario: A local candidate holds a grade-80 job at 20% more cost
- **WHEN** A fixture gives a local candidate 300 attempts with 270 successes and a cost for each success 20% higher than the current model, whose grade is 80.
- **THEN** The rule returns `move`, and the trial record holds the p-value and the interval that the rule read.

### Requirement: Local move reaches grade 80
The decision rule MUST NOT return `move` for a `local` candidate whose point grade is below 80.

#### Scenario: A local candidate holds a grade-60 job at p 0.70
- **WHEN** A fixture gives a local candidate 300 attempts with 210 successes while the current model's grade is 60.
- **THEN** The rule returns `continue`, because the point grade 70 is below the grade 80 that a move to the local model requires.

### Requirement: Compare only after the minimum sample
The decision rule SHALL compare the two sides only after `min_attempts` attempts on each side, or at `max_days`, and MUST return `continue` before that.

#### Scenario: Ten attempts on each side
- **WHEN** A fixture gives each side 10 attempts and the trial sets `min_attempts = 30`.
- **THEN** The rule returns `continue` and the trial stays open.

### Requirement: Result line names the trial and the model
The result line of an attempt of a trial MUST hold `trial=<name>` and `model=<model>`.

#### Scenario: An attempt routed to the candidate
- **WHEN** A `share` trial routes an item to the candidate and the step writes its result line.
- **THEN** The line holds `trial=<name>` and `model=<candidate>`.

### Requirement: Pending a person after the merge
After the merge, a person SHALL start a trial with a pull request that sets `roadmap.model_trials`, and this item SHALL start no trial.

#### Scenario: Default settings hold no model trial
- **WHEN** `Settings()` loads the default configuration.
- **THEN** `roadmap.model_trials` is empty.
