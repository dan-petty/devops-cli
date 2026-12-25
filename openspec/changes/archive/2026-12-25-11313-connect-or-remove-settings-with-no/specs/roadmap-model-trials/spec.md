# Spec Delta

## MODIFIED Requirements

### Requirement: Model trial settings
The settings MUST accept a list of model trials under `roadmap.model_trials`; each trial MUST name `task`, `candidate` and `mode`; the optional keys `name` and `share` stay, and `share` has the default 0.2; and the default list MUST be empty.

#### Scenario: One share trial is loaded and the default list is empty
- **WHEN** A test builds the settings with `roadmap.model_trials` set to one trial with `mode = share` and `share = 0.2`, and builds the settings with no such key.
- **THEN** The first settings hold one trial with `mode = share` and `share = 0.2`, and the second settings hold no trial.

## REMOVED Requirements

### Requirement: Revert on a worse candidate
**Reason**: `evaluate_trial`, the decision rule, had no caller outside its own test (#11313), and no open item asks for the rule.
**Migration**: `devops roadmap eval grades --by-model` gives the grade of each model from the result lines.

### Requirement: Revert on a window with no success
**Reason**: `evaluate_trial`, the decision rule, had no caller outside its own test (#11313).
**Migration**: None. No code ended a trial by itself.

### Requirement: Move only when the grade holds
**Reason**: `evaluate_trial`, the decision rule, had no caller outside its own test (#11313).
**Migration**: None. A person moves a job to another model with a pull request.

### Requirement: Local move reaches grade 80
**Reason**: `evaluate_trial`, the decision rule, had no caller outside its own test (#11313).
**Migration**: None.

### Requirement: Compare only after the minimum sample
**Reason**: `evaluate_trial`, the decision rule, had no caller outside its own test (#11313). Only the rule read `min_attempts` and `max_days`, so the trial settings drop them, and `reason` with them.
**Migration**: Edit each entry of `roadmap.model_trials` by hand to remove `min_attempts`, `max_days` and `reason`, because `devops config unset` cannot reach a list entry; an entry with an unknown key stops the settings from loading. The default list is empty.
