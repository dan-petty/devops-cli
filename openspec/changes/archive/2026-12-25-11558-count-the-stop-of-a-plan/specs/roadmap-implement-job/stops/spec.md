## ADDED Requirements

### Requirement: A stop of a plan draft is a stage result
When the watch row stops an item whose pull request is its plan and not its delivery, the `stopped` result line SHALL be for `stage` with `row=watch` and the pull request in `pull`, and the grade report SHALL count one stopped stage attempt for that plan. A stop of a delivery draft SHALL stay an `implement` result, also when the delivery uses the plan branch.

#### Scenario: A plan draft stop after its review fix rounds
- **WHEN** the reviews of an open plan draft use up their fix rounds and the watch row stops its item
- **THEN** the round logs one `job=stage` `result=stopped` line with `row=watch` and the plan pull request, writes no `job=implement` line for the item, and keeps the stop comment, Status Blocked and `implement.result` stopped

#### Scenario: A delivery stop on the plan branch
- **WHEN** a delivery draft whose `implement.pr` names its pull request uses the plan branch and the watch row stops its item
- **THEN** the round logs one `job=implement` `result=stopped` line with `step=pull_request` and `error=none` and no `job=stage` line

## MODIFIED Requirements

### Requirement: The result line of a stop names its step and its error
The `stopped` result line of implement SHALL hold `step=<step key>` and `error=<exception class>` and no reason text. The runner SHALL record the step key in `implement.stop_step` and the error in `implement.stop_error`, and each clear of `implement.stopped` SHALL clear them. A stop that the runner did not record SHALL write `step=none` and `error=none`. The `stopped` line of the watch row for a delivery draft SHALL write `step=pull_request` and `error=none`.

#### Scenario: A stopped run at the pull request step
- **WHEN** a test reports an implement Job whose record holds the step key `pull_request` and the error `PublishRefusedError`
- **THEN** the line holds `step=pull_request` and `error=PublishRefusedError`, holds neither `pull request` nor `step=other`, and holds no reason text

#### Scenario: A stop that the runner did not record
- **WHEN** a test reports a stopped implement Job whose record holds no step key and no error
- **THEN** the line holds `step=none` and `error=none`

#### Scenario: A stop of the watch row
- **WHEN** the watch row stops the item of a delivery draft
- **THEN** its `stopped` line holds `step=pull_request` and `error=none`
