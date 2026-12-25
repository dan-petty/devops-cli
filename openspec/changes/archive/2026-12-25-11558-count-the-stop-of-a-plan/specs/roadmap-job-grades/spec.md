## ADDED Requirements

### Requirement: A watch-row stop of a plan counts one stage attempt
For each `stage` `stopped` line with `row=watch` and `pull` that names a plan pull request, the grade report SHALL take one `staged` line of the same repository, item and `plan` out of the window attempts, successes and first passes, capped by the staged lines of that plan. The stop line SHALL count as written. Version rows, trend windows, the dashboard and the plan outcome count lines as written.

#### Scenario: One staged line and the stop of the same plan
- **WHEN** the window holds one `job=stage` `result=staged` line with `plan` 30 and `first_pass=true` and one `job=stage` `result=stopped` line with `row=watch`, `pull` 30 and class `no_change_in_fix` for the same item
- **THEN** the `stage` row has 1 attempt, 0 successes and 0 first passes, and `no_change_in_fix` is a failure class of the row

#### Scenario: A stop with no staged line
- **WHEN** the window holds a `stage` watch-row stop line for a plan with no `staged` line of the same repository, item and `plan`
- **THEN** the `stage` row counts the stop line as written

#### Scenario: A staged line with no stop
- **WHEN** the window holds one `stage` `staged` line and no watch-row stop of its plan
- **THEN** the `stage` row counts one attempt and one success
