# Spec Delta

## MODIFIED Requirements

### Requirement: A retry gives a draft with a failed check back to the watch row
When no stop and no runner Job holds an item, its draft of `implement.pr` with no owner label SHALL be a delivery draft while a check of the head failed or was cancelled, but not when `implement.result` is `yielded`. `implement: retry` then gives the draft back to the row for each later head too. The implement Job leaves out such a draft, so the row SHALL stop the item again when no unit repairs the check. With a conflict too, the row SHALL start the fix-conflict unit that the retry restarted.

#### Scenario: The unit ends again after a retry
- **WHEN** `implement: retry` cleared the stop for a failed check, and each new attempt of the unit of the head and the check ends `failed` with the class `provider`
- **THEN** the item is Blocked again with the class `provider` and a new stop comment, and the next `implement: retry` starts the unit again

#### Scenario: A new head after a retry
- **WHEN** a person or the restarted unit pushes a new head after `implement: retry`, its `Tests & Coverage` check fails, and its last fix round ends `failed`
- **THEN** the item is Blocked again with a new stop comment, and with the class of that round, or `test` for a round with no class

#### Scenario: A retry of a stop whose Job left no result
- **WHEN** `implement: retry` cleared a stop of the kind `job`, so `implement.result` is empty or `skipped`, and each fix round of the failed `Tests & Coverage` check ends `failed` with the class `provider`
- **THEN** the item is Blocked again with the class `provider` and one new stop comment

#### Scenario: A branch with a commit by a person after a retry
- **WHEN** `implement: retry` cleared the stop, the `Tests & Coverage` check of the head fails, and the head branch holds a commit by a person
- **THEN** the row creates no fix Job and does not stop the item, and the one comment on the pull request says why no fix round runs

#### Scenario: A Job runs or waits after a retry
- **WHEN** after `implement: retry` the fix-checks Job of the failed check runs or waits for a model place, or an implement Job of the item runs, waits or has no report
- **THEN** the row does not stop the item

#### Scenario: A retry before the report of the last Job
- **WHEN** the step recorded the end of its round, the row stopped the item, and the owner comments `implement: retry` while the fix-checks Job still runs
- **THEN** the item gets no stop while that Job runs, and it is Blocked again after the row reported that Job

#### Scenario: A check that no unit takes after a retry
- **WHEN** `implement: retry` cleared the stop, and a check of the head is cancelled or has a class that no unit repairs
- **THEN** the item is Blocked again with the class `ci_infra`

#### Scenario: A green draft with a conflict after a retry
- **WHEN** `implement: retry` cleared the stop, the checks of the head pass, and the draft has a conflict with its base
- **THEN** the row does not stop the item, and the implement Job takes that draft when its branch holds only commits of the App

#### Scenario: A conflict and a failed check after a retry
- **WHEN** `implement: retry` cleared the stop, the head of a delivery draft has a conflict and one failed required check, and its fix-conflict unit ended without resolving
- **THEN** two watch row rounds create one new fix-conflict Job for that head and do not stop the item again
