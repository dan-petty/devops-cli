## ADDED Requirements

### Requirement: A cancelled check of a delivery draft gets one cancel try
The watch row SHALL give the first cancelled check of a delivery draft one new try before the stop: it SHALL push one empty commit on the head branch, then write `implement.cancel_try` with the pull request and the head of the check, with no comment, Status or result line. A check that is cancelled again on a later head SHALL stop the item with the class `ci_infra`, and the comment SHALL name the try. A failed push SHALL stop the item in that round, with no mark and no try in the comment.

#### Scenario: One cancelled check on a head with no try
- **WHEN** a watch round reads a drafted delivery draft whose checks hold one check in the `CANCEL` bucket and no check in the `FAIL` bucket, and the record of the item holds no `implement.cancel_try`
- **THEN** the round sends one commit on the head branch of the pull request with the head as its parent and one update of the branch ref, writes `implement.cancel_try` as `<pull>:<head sha>`, posts no comment, writes no result line and leaves the Status In Review

#### Scenario: The check is cancelled again on a later head
- **WHEN** a watch round reads a drafted delivery draft on a head that is not the head in its `implement.cancel_try` mark, and a check is in the `CANCEL` bucket
- **THEN** the round sets the Status Blocked and `implement.failure` to `ci_infra`, posts one stop comment that names the one new try, and sends no commit and no update of the branch ref

#### Scenario: GitHub does not take the push
- **WHEN** the first cancelled check of a delivery draft gets its try, and GitHub refuses the commit or the update of the branch ref
- **THEN** the round sets the Status Blocked and `implement.failure` to `ci_infra`, posts one stop comment that names no try, and writes no `implement.cancel_try`

#### Scenario: A repeated round on the same head
- **WHEN** a second watch round reads the same head and the same check in the `CANCEL` bucket after the first round wrote `implement.cancel_try` for that head
- **THEN** the round sends no commit, no update of the branch ref, no second `implement.cancel_try` write, no comment and no stop

#### Scenario: A failed check beside a cancelled check
- **WHEN** a watch round reads a drafted delivery draft whose checks hold one check in the `FAIL` bucket and one check in the `CANCEL` bucket
- **THEN** the round follows the failed-check path of the item: it starts a fix-checks unit when the mode is `on` and the class of the failed check is in `FIX_CHECK_CLASSES`, else it stops the item, and it writes no commit and no `implement.cancel_try`

## MODIFIED Requirements

### Requirement: The watch row stops the item of a delivery draft that no actor takes
A delivery draft is the draft of `implement.pr` that the ready path takes, with no owner label. Its failed check has a repair owner only in mode `on`, for a class in FIX_CHECK_CLASSES, while its unit has not ended with no repair. For each other failed check, for a cancelled check that spent the cancel try, the latest run of each name, and for a conflict, the `stop` due step SHALL stop the item once: one stop comment, Status Blocked, `implement.stopped`, the class and `implement.result` stopped.

#### Scenario: A failed check that no unit repairs
- **WHEN** the `Semantic PR title` check of a drafted delivery draft fails, and the row runs three rounds
- **THEN** the item is Blocked with the class `ci_infra`, and it holds one stop comment that names `Semantic PR title`

#### Scenario: A cancelled check
- **WHEN** the `Tests & Coverage` check of a drafted delivery draft is cancelled on a head that is not the head of the `implement.cancel_try` mark of the item
- **THEN** the item is Blocked with the class `ci_infra`, and it holds one stop comment that names the check and the one new try

#### Scenario: A conflict
- **WHEN** a drafted delivery draft has passing checks and a conflict with its base
- **THEN** the item is Blocked with the class `conflict`, and it holds one stop comment that names the conflict

#### Scenario: A unit that ended with no repair
- **WHEN** the fix-checks unit of the head and the failed `Tests & Coverage` check of a drafted delivery draft ended with the result `failed` and no failure class, in mode `on`
- **THEN** the item is Blocked with the class `test` and `implement.result` stopped

#### Scenario: A mode other than on
- **WHEN** the `Tests & Coverage` check of a drafted delivery draft fails in mode `plan` or `off`
- **THEN** the item is Blocked with the class `test`

#### Scenario: A unit owns the check
- **WHEN** the `Tests & Coverage` check of a drafted delivery draft fails in mode `on`, and no unit of the head and the check ended
- **THEN** the row starts a fix Job with `--confirm`, and the item stays In Review

#### Scenario: A Staged item delivers on its plan pull request
- **WHEN** the drafted delivery draft is also the plan pull request of its item, and it has a cancelled check that spent the cancel try or a conflict
- **THEN** the item is Blocked, as for another delivery draft

#### Scenario: A claimed item
- **WHEN** the item or the pull request of a drafted delivery draft with a cancelled check holds an owner label
- **THEN** the row stops nothing

#### Scenario: A stop, then green checks
- **WHEN** the row stopped the item for a cancelled check, and the check passes on the same head
- **THEN** the row runs no ready path, and the item stays Blocked

#### Scenario: A cancelled run beside a newer passing run
- **WHEN** the rollup holds a cancelled run of a check and a newer passing run of the same check
- **THEN** the row stops nothing and runs the ready path

### Requirement: A retry gives a draft with a failed check back to the watch row
When no stop and no runner Job holds an item, its draft of `implement.pr` with no owner label SHALL be a delivery draft while a check failed or was cancelled, but not when `implement.result` is `yielded`. `implement: retry` gives the draft back to the row. The implement Job leaves out such a draft, so the row SHALL stop it again when no unit repairs the check, after the one cancel try of a cancelled check. A conflict SHALL start the fix-conflict unit that the retry restarted.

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
- **WHEN** after `implement: retry` the fix-checks Job of the failed check runs or waits on a model place, or an implement Job of the item runs, waits or has no report
- **THEN** the row does not stop the item

#### Scenario: A retry before the report of the last Job
- **WHEN** the step recorded the end of its round, the row stopped the item, and the owner comments `implement: retry` while the fix-checks Job still runs
- **THEN** the item gets no stop while that Job runs, and it is Blocked again after the row reported that Job

#### Scenario: A check that no unit takes after a retry
- **WHEN** `implement: retry` cleared the stop, and a check of the head is cancelled or has a class that no unit repairs
- **THEN** a cancelled check gets one new try first and the item stops with the class `ci_infra` when the check is cancelled again on that new head, while a check of a class that no unit repairs stops the item with the class `ci_infra` in that round

#### Scenario: A green draft with a conflict after a retry
- **WHEN** `implement: retry` cleared the stop, the checks of the head pass, and the draft has a conflict with its base
- **THEN** the row does not stop the item, and the implement Job takes that draft when its branch holds only commits of the App

#### Scenario: A conflict and a failed check after a retry
- **WHEN** `implement: retry` cleared the stop, the head of a delivery draft has a conflict and one failed required check, and its fix-conflict unit ended without resolving
- **THEN** two watch row rounds create one new fix-conflict Job for that head and do not stop the item again

### Requirement: A stop after a fix round names the class of the last round
When the last round of the fix-checks unit of the head had a failure class, the stop of a delivery draft for a failed check or for the reviews SHALL have that class, and its comment SHALL say that the last fix round ended with that class and pushed no change. The comment SHALL also name the action left of that class in `ACTION_BY_CLASS`, such as `raise_limit` for `oom`. A lost round SHALL give no stop while an attempt of its unit is left.

#### Scenario: The model gateway ended each round
- **WHEN** each fix round of a head whose reviews ask for a fix, or whose `Tests & Coverage` check failed, ends `failed` with the class `provider`
- **THEN** the item stays In Review until the last attempt ended, and the stop then has the class `provider`, and its comment names `provider` and does not say that the last fix changed nothing

#### Scenario: The agent used its limit
- **WHEN** the fix round of a head whose reviews ask for a fix ends `failed` with the class `limit_reached`
- **THEN** the item gets one stop with the class `limit_reached`, after one attempt

#### Scenario: The agent changed nothing
- **WHEN** the fix round of a head whose reviews ask for a fix ends `failed` with no class
- **THEN** the item gets one stop with the class `no_change_in_fix`

#### Scenario: A cancelled check after a fix round
- **WHEN** a fix round of the head ended `failed` with a failure class, a newer run of the check is cancelled, and the item spent its cancel try
- **THEN** the item gets one stop with the class `ci_infra`

#### Scenario: A unit that ended for its memory stops the item
- **WHEN** the fix-checks unit of a failed check of a delivery draft ended with the outcome `none` and the class `oom`, and the watch row stops the item
- **THEN** the item is Blocked with the class `oom`, and its stop comment names `oom` and `raise_limit`
