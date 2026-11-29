## ADDED Requirements

### Requirement: Row 9 evaluates the latest run of each check
When the head of the template pull request holds multiple check runs for the same check, `_read_checks` SHALL keep only the latest run of each check (`latest_run_of_each_check`) when deciding `ended`, `passed`, `successful`, `skipped`, and `failed`.

#### Scenario: Newer success replaces an older cancelled run
- **WHEN** the head commit holds an older completed check run with conclusion `cancelled` and a newer completed run of the same check with conclusion `success`
- **THEN** row 9 treats the check as passed and lets rows 10 and 11 continue

#### Scenario: Newer failure replaces an older passed run
- **WHEN** the head commit holds an older completed check run with conclusion `success` and a newer completed run of the same check with conclusion `failure`
- **THEN** row 9 fails and names the check as failed
