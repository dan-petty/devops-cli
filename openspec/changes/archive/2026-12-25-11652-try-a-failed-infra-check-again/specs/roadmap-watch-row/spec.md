## RENAMED Requirements

- FROM: `### Requirement: A cancelled check of a delivery draft gets one cancel try`
- TO: `### Requirement: A delivery draft gets one try for a cancelled check or a failed infrastructure check`

## MODIFIED Requirements

### Requirement: A delivery draft gets one try for a cancelled check or a failed infrastructure check
The watch row SHALL give a delivery draft one new try before the stop when a check is cancelled or a failed check has class `ci_infra`. It SHALL push one empty commit on the head branch and write `implement.cancel_try` as `<pull>:<head sha>`, with no comment, Status or result line. A check that fails or is cancelled again on a later head SHALL stop the item with class `ci_infra` and a comment that names the try. A failed push SHALL stop it with no mark and no try in the comment.

#### Scenario: One cancelled check on a head with no try
- **WHEN** a watch round reads a drafted delivery draft whose checks hold one check in the `CANCEL` bucket and no check in the `FAIL` bucket, and the record of the item holds no `implement.cancel_try`
- **THEN** the round sends one commit on the head branch of the pull request with the head as its parent and one update of the branch ref, writes `implement.cancel_try` as `<pull>:<head sha>`, posts no comment, writes no result line and leaves the Status In Review

#### Scenario: First failed infrastructure check on a head with no try
- **WHEN** a watch round reads a drafted delivery draft whose checks hold one failed check of class `ci_infra`, no failed check of a class in `FIX_CHECK_CLASSES`, each other check passed, and the record of the item holds no `implement.cancel_try`
- **THEN** the round sends one commit on the head branch of the pull request with the head as its parent and one update of the branch ref, writes `implement.cancel_try` as `<pull>:<head sha>`, posts no comment, writes no result line and leaves the Status In Review

#### Scenario: The check is cancelled again on a later head
- **WHEN** a watch round reads a drafted delivery draft on a head that is not the head in its `implement.cancel_try` mark, and a check is in the `CANCEL` bucket
- **THEN** the round sets the Status Blocked and `implement.failure` to `ci_infra`, posts one stop comment that names the one new try, and sends no commit and no update of the branch ref

#### Scenario: The failed infrastructure check fails again on a later head
- **WHEN** a watch round reads a drafted delivery draft on a head that is not the head in its `implement.cancel_try` mark, and a check of class `ci_infra` is in the `FAIL` bucket with no failed check of a class in `FIX_CHECK_CLASSES`
- **THEN** the round sets the Status Blocked and `implement.failure` to `ci_infra`, posts one stop comment that names the one new try, and sends no commit and no update of the branch ref

#### Scenario: A cancelled check after the try of a failed infrastructure check
- **WHEN** the record of the item holds `implement.cancel_try` for an earlier head, and a watch round reads a later head whose checks hold a cancelled check and no failed check
- **THEN** the round sets the Status Blocked and `implement.failure` to `ci_infra`, posts one stop comment that names the one new try, and sends no commit, no update of the branch ref and no second mark

#### Scenario: A failed infrastructure check after the try of a cancelled check
- **WHEN** the record of the item holds `implement.cancel_try` for an earlier head, and a watch round reads a later head whose checks hold a failed check of class `ci_infra` and no failed check of a class in `FIX_CHECK_CLASSES`
- **THEN** the round sets the Status Blocked and `implement.failure` to `ci_infra`, posts one stop comment that names the one new try, and sends no commit, no update of the branch ref and no second mark

#### Scenario: GitHub does not take the push
- **WHEN** a first cancelled check or a first failed check of class `ci_infra` of a delivery draft gets its try, and GitHub refuses the commit or the update of the branch ref
- **THEN** the round sets the Status Blocked and `implement.failure` to `ci_infra`, posts one stop comment that names no try, and writes no `implement.cancel_try`

#### Scenario: A failed check beside a cancelled check
- **WHEN** a watch round reads a drafted delivery draft whose checks hold one failed check of a class in `FIX_CHECK_CLASSES` and one cancelled check
- **THEN** the round follows the failed-check path of the item: it starts a fix-checks unit when the mode is `on` and the unit has not ended, else it stops the item with the class of the failed check, and it writes no commit and no `implement.cancel_try`

#### Scenario: A repeated round on the same head
- **WHEN** a second watch round reads the same head and the same cancelled check or the same failed check of class `ci_infra` after the first round wrote `implement.cancel_try` for that head
- **THEN** the round sends no commit, no update of the branch ref, no second `implement.cancel_try` write, no comment and no stop

### Requirement: The watch row stops the item of a delivery draft that no actor takes
A delivery draft is a draft of `implement.pr` that the ready path takes with no owner label. A failed check has a repair owner only in mode `on` for a class in FIX_CHECK_CLASSES until its unit ends with no repair. For each other failed check, a cancelled or failed infrastructure check that spent its one try, the latest run of each name and a conflict, the `stop` due step SHALL stop the item once: one stop comment, Status Blocked, `implement.stopped`, the class and `implement.result` stopped.

#### Scenario: A failed check that no unit repairs
- **WHEN** the `Semantic PR title` check of a drafted delivery draft fails on a head that is not the head of the `implement.cancel_try` mark of the item, and the row runs three rounds
- **THEN** the item is Blocked with the class `ci_infra`, and it holds one stop comment that names `Semantic PR title` and the one new try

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
- **WHEN** the drafted delivery draft is also the plan pull request of its item, and it has a cancelled or failed infrastructure check that spent the one try or a conflict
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
With no stop and no runner Job on the item, its draft of `implement.pr` with no owner label SHALL be a delivery draft while a check failed or was cancelled, but not when `implement.result` is `yielded`. `implement: retry` gives it back to the row. The implement Job leaves out such a draft, so the row SHALL stop it when no unit repairs the check, after the one try of a cancelled or failed `ci_infra` check. A conflict SHALL start the fix-conflict unit that the retry restarted.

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
- **WHEN** `implement: retry` cleared the stop, and a check of the head is cancelled, is a failed check of class `ci_infra`, or is a failed check of a class that a fix-checks Job repairs with no unit that owns it
- **THEN** a cancelled check or a failed check of class `ci_infra` gets one new try first and the item stops with the class `ci_infra` when that check fails or is cancelled again on that new head, while a failed check of a class that a fix-checks Job repairs stops the item in that round with the class of the check

#### Scenario: A green draft with a conflict after a retry
- **WHEN** `implement: retry` cleared the stop, the checks of the head pass, and the draft has a conflict with its base
- **THEN** the row does not stop the item, and the implement Job takes that draft when its branch holds only commits of the App

#### Scenario: A conflict and a failed check after a retry
- **WHEN** `implement: retry` cleared the stop, the head of a delivery draft has a conflict and one failed required check, and its fix-conflict unit ended without resolving
- **THEN** two watch row rounds create one new fix-conflict Job for that head and do not stop the item again

## ADDED Requirements

### Requirement: The one new try adds nothing to a branch with a commit by a person
When the head branch holds a commit by a person, by the rule of the fix units, the watch row SHALL push no commit for the one new try and SHALL write no `implement.cancel_try`. The item SHALL stop in that round with the class `ci_infra`, and the comment SHALL name no try.

#### Scenario: A failed infrastructure check on a branch with a commit by a person
- **WHEN** a watch round reads a drafted delivery draft with a cancelled check or a failed check of class `ci_infra`, the record of the item holds no `implement.cancel_try`, and the head branch holds a commit by a person
- **THEN** the round sends no commit and no update of the branch ref, writes no `implement.cancel_try`, and sets the Status Blocked with the class `ci_infra` and one stop comment

### Requirement: A failed check of a fix-checks class keeps its path
The watch row SHALL keep the fix-checks path for a failed check whose class is in `FIX_CHECK_CLASSES`, also when a failed check of class `ci_infra` is on the same head. It SHALL record no try and start no new head. When no fix-checks unit owns the failed check, the row SHALL stop the item with the class of that check.

#### Scenario: Tests and Coverage fails beside an infrastructure check
- **WHEN** a drafted delivery draft in mode `on` has a failed `Tests & Coverage` check and a failed check of class `ci_infra` on the same head
- **THEN** the row starts a fix-checks unit for `Tests & Coverage`, stops no item, records no `implement.cancel_try`, and sends no commit and no update of the branch ref

#### Scenario: An infrastructure failure precedes the fix-check failure in the rollup
- **WHEN** the rollup lists a failed check of class `ci_infra` before a failed `Tests & Coverage` check on a drafted delivery draft in mode `on`
- **THEN** the row starts a fix-checks unit for `Tests & Coverage`, stops no item, records no `implement.cancel_try`, and sends no commit and no update of the branch ref

### Requirement: A join gate does not prevent the try
The watch row SHALL ignore a failed join-gate check when another failed check is on the same head when it finds the cause of a failed check of class `ci_infra`. The join-gate table SHALL hold the fixed names of gates that only join other checks, with `CI gate` as its one entry. A failed join gate that is the only failed check SHALL keep its check path.

#### Scenario: CI gate fails beside an infrastructure check
- **WHEN** a drafted delivery draft has a failed `CI gate` check and a failed `K8s / Validate` check of class `ci_infra` on the same head, and the record of the item holds no `implement.cancel_try`
- **THEN** the row starts one try for `K8s / Validate` with one commit on the head branch and one update of the branch ref, writes `implement.cancel_try` for the head, posts no comment, starts no fix-checks unit and stops no item

#### Scenario: CI gate is the only failed check
- **WHEN** a drafted delivery draft has one failed `CI gate` check, no other failed or cancelled check, and the record of the item holds no `implement.cancel_try`
- **THEN** the row starts one try for `CI gate` with one commit on the head branch and one update of the branch ref, writes `implement.cancel_try` for the head, posts no comment and stops no item

### Requirement: The try adds no token permission
The try SHALL make its new head with the GitHub permissions that the Service token holds today. It SHALL use the existing push path for `contents: write` and SHALL send no request that needs `actions: write` or another new permission.

#### Scenario: The try sends no request for a new permission
- **WHEN** a test runs the try of a failed infrastructure check against the fake GitHub client
- **THEN** the round sends only the read of the head commit, the create of the new commit and the update of the branch ref, sends no Actions re-run request, and records the new head through the existing push path
