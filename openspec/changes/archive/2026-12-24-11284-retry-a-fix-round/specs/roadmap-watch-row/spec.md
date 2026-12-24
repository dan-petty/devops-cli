## ADDED Requirements

### Requirement: A stop after a fix round names the class of the last round
When the last round of the fix-checks unit of the head had a failure class, the stop of a delivery draft for a failed check or for the reviews SHALL have that class, and its comment SHALL say that the last fix round ended with that class and pushed no change. A lost round SHALL give no stop while an attempt of its unit is left.

#### Scenario: The model gateway ended each round
- **WHEN** each fix round of a head whose reviews ask for a fix, or whose `Tests & Coverage` check failed, ends `failed` with the class `provider`
- **THEN** the item stays In Review until the last attempt ended, and the stop then has the class `provider`, and its comment names `provider` and does not say that the last fix changed nothing

#### Scenario: The agent used its limit
- **WHEN** the fix round of a head whose reviews ask for a fix ends `failed` with the class `limit_reached`
- **THEN** the item gets one stop with the class `limit_reached`, after one attempt

#### Scenario: The agent changed nothing
- **WHEN** the fix round of a head whose reviews ask for a fix ends `failed` with no class
- **THEN** the item gets one stop with the class `no_change_in_fix`

### Requirement: A retry gives a draft with a failed check back to the watch row
After `implement: retry` clears the stop of an item, its draft of `implement.pr` with no owner label SHALL also be a delivery draft while the head has a failed or cancelled check and a fix-checks unit that the retry started again. The implement Job leaves out such a draft, so the end of the unit SHALL stop the item again.

#### Scenario: The unit ends again after a retry
- **WHEN** `implement: retry` cleared the stop for a failed check, and each new attempt of the unit of the head and the check ends `failed` with the class `provider`
- **THEN** the item is Blocked again with the class `provider` and a new stop comment, and the next `implement: retry` starts the unit again

#### Scenario: A cancelled check after a retry
- **WHEN** `implement: retry` started a fix-checks unit of the head again, and the check is cancelled
- **THEN** the item is Blocked with the class `ci_infra`

#### Scenario: A green draft with a conflict after a retry
- **WHEN** `implement: retry` started a fix-checks unit of the head again, the checks of the head pass, and the draft has a conflict with its base
- **THEN** the row does not stop the item, because the implement Job takes that draft

## MODIFIED Requirements

### Requirement: The watch row stops the item of a delivery draft that no actor takes
A delivery draft is the draft of `implement.pr` that the ready path takes, with no owner label. Its failed check has a repair owner only in mode `on`, for a class in FIX_CHECK_CLASSES, while the unit of the head and the check has not ended with no repair. For each other failed or cancelled check, the latest run of each name, and for a conflict, the `stop` due step SHALL stop the item once: one stop comment, Status Blocked, `implement.stopped`, the class and `implement.result` stopped.

#### Scenario: A failed check that no unit repairs
- **WHEN** the `Semantic PR title` check of a drafted delivery draft fails, and the row runs three rounds
- **THEN** the item is Blocked with the class `ci_infra`, and it holds one stop comment that names `Semantic PR title`

#### Scenario: A cancelled check
- **WHEN** the `Tests & Coverage` check of a drafted delivery draft is cancelled
- **THEN** the item is Blocked with the class `ci_infra`, and it holds one stop comment that names the check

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
- **WHEN** the drafted delivery draft is also the plan pull request of its item, and it has a cancelled check or a conflict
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
