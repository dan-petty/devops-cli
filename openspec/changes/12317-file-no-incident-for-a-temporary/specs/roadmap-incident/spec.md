# Spec Delta

## ADDED Requirements

### Requirement: An unfinished run or a recent first attempt files no incident
The incident job SHALL file no incident for a red required check of `main` whose GitHub Actions workflow run GitHub has not completed, whatever the attempt number. It SHALL file no incident for such a check whose workflow run completed in its first attempt less than 15 minutes before the evaluation. It SHALL file the incident for a check whose completed workflow run is in its second or later attempt, and for a check whose first attempt completed 15 minutes or more before the evaluation.

#### Scenario: First attempt completed 5 minutes ago
- **WHEN** `evaluate_required_check_triggers` runs for a red required check of `main` whose workflow run holds `run_attempt` 1 and `status` `completed` with an `updated_at` 5 minutes before `now`
- **THEN** the function returns no signal for that check

#### Scenario: Workflow run not completed
- **WHEN** `evaluate_required_check_triggers` runs for a red required check of `main` whose workflow run holds `run_attempt` 1, `status` `in_progress` and an `updated_at` 1 minute before `now`
- **THEN** the function returns no signal for that check

#### Scenario: Second attempt in progress
- **WHEN** `evaluate_required_check_triggers` runs for a red required check of `main` whose workflow run holds `run_attempt` 2 and `status` `in_progress`
- **THEN** the function returns no signal for that check

#### Scenario: Second attempt completed
- **WHEN** `evaluate_required_check_triggers` runs for a red required check of `main` whose workflow run holds `run_attempt` 2 and `status` `completed` with an `updated_at` 5 minutes before `now`
- **THEN** the function returns one signal for that check

#### Scenario: First attempt completed 15 minutes ago
- **WHEN** `evaluate_required_check_triggers` runs for a red required check of `main` whose workflow run holds `run_attempt` 1 and `status` `completed` with an `updated_at` 15 minutes before `now`
- **THEN** the function returns one signal for that check

### Requirement: A red required check with no workflow run files the incident
When the check run names no check suite, when no workflow run of the head commit holds that check suite, when the workflow run holds no end time, or when the read of the workflow runs fails, the incident job SHALL file the incident for the red required check as it does when no rerun can start.

#### Scenario: Check run with no check suite
- **WHEN** `evaluate_required_check_triggers` runs for a red required check of `main` whose check run holds no `check_suite`, and the workflow runs of the head commit hold no run for it
- **THEN** the function returns one signal for that check

#### Scenario: The workflow-run read fails
- **WHEN** `evaluate_required_check_triggers` runs for a red required check of `main` whose check run holds a check suite, and GitHub refuses the read of the workflow runs of the head commit
- **THEN** the function returns one signal for that check and no error escapes
