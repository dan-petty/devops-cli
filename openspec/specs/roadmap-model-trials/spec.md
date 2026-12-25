# roadmap-model-trials Specification

## Purpose

Configure, route, and record `share` and `shadow` model-tier trials for roadmap workflows without mutating configured task settings (`#5177`).

## Requirements

### Requirement: Model trial settings
The settings MUST accept a list of model trials under `roadmap.model_trials`; each trial MUST name `task`, `candidate` and `mode`; the optional keys `name` and `share` stay, and `share` has the default 0.2; and the default list MUST be empty.

#### Scenario: One share trial is loaded and the default list is empty
- **WHEN** A test builds the settings with `roadmap.model_trials` set to one trial with `mode = share` and `share = 0.2`, and builds the settings with no such key.
- **THEN** The first settings hold one trial with `mode = share` and `share = 0.2`, and the second settings hold no trial.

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
