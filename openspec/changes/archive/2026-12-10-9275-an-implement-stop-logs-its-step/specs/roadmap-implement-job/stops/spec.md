## ADDED Requirements

### Requirement: The Job line of a stop names its step, check, error and reason
`RunReport.stop` SHALL write one Job line that holds the failure class, the action left, the step key, the check name, the class name of the error and the reason. The reason SHALL be masked, cut to its first line and cut to 300 characters. Each error handler of the run (the rebase, the agent and the publish handler) SHALL give the class name of its exception to the stop as `StopFacts.error`.

#### Scenario: A stop with a secret in its reason
- **WHEN** a test calls `RunReport.stop` with the step `push`, the check `pre-commit`, and a reason that holds a secret, a second line and more than 300 characters
- **THEN** the Job line holds `Step: push`, `Check: pre-commit` and `Reason:` with the first line of the masked reason cut to 300 characters, and the secret value is not in the output

#### Scenario: Publish refuses a workflow file
- **WHEN** a test sends a `PublishRefusedError` through the publish handler of `implement_phases.py`
- **THEN** the Job line holds `Step: push` and `Error: PublishRefusedError`

### Requirement: The result line of a stop names its step and its error
The `stopped` result line of implement SHALL hold `step=<step key>` and `error=<exception class>` and no reason text. The runner SHALL record the step key in `implement.stop_step` and the error in `implement.stop_error`, and each clear of `implement.stopped` SHALL clear them. A stop that the runner did not record SHALL write `step=none` and `error=none`. The `stopped` line of the watch row SHALL write `step=pull_request` and `error=none`.

#### Scenario: A stopped run at the pull request step
- **WHEN** a test reports an implement Job whose record holds the step key `pull_request` and the error `PublishRefusedError`
- **THEN** the line holds `step=pull_request` and `error=PublishRefusedError`, holds neither `pull request` nor `step=other`, and holds no reason text

#### Scenario: A stop that the runner did not record
- **WHEN** a test reports a stopped implement Job whose record holds no step key and no error
- **THEN** the line holds `step=none` and `error=none`

#### Scenario: A stop of the watch row
- **WHEN** the watch row stops the item of a delivery draft
- **THEN** its `stopped` line holds `step=pull_request` and `error=none`
