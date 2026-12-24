# Design

## Decisions

- **One rule says that a round is lost.** `is_lost(outcome, failure)` in `fix_checks_row.py` is true for the outcome `none`, and for `failed` with a class whose action in `ACTION_BY_CLASS` is `retry`. The watch row reads it for the next attempt, and the step reads it before it writes the end of a round. Thus the two places that can end a unit cannot disagree, and there is no second list of classes.
- **The table selects the classes.** These classes give a `failed` round the next attempt:
  - `provider`: the gateway or the model gave no answer. The two failed rounds of the 7 days before 2026-12-24 have this class.
  - `ci_infra`: the run broke, for example the hooks of the checkout did not install. It is also the class of a failed hook that no rule of the table names. The implement job continues a stop with this class too.
  - `timeout`: the agent phase came to its own time limit, and `publish` reported it. The model gateway can be slow for some hours, and the implement job continues a stop with this class too. No fix round had it in those 7 days.
  - `network`, `unschedulable` and `form_check`: the table gives them the same action. The step does not report them now.
- **These rounds do not get a next attempt:**
  - `skipped` with the class `head_moved`. The action of the class is `retry`, but the result is not `failed`. The new head is a new unit.
  - The outcome `deadline`. Its class is also `timeout`, but the outcome is not `failed`. The Job left no report, and a step that is too slow for its Job would come again.
  - The outcome `error`. It is a typed stop, such as a refused checkout, and it would come again.
  - `wait` and `stopped`. The step judged the log or the rebase, and the same input gives the same answer.
  - `failed` with no class, or with `limit_reached`. The agent answered and changed nothing, or it used its limit.
- **A lost round writes nothing in the step.** A moved head does the same. The row then writes the outcome and the class in `fix_checks.units`. The result line and the counter of each attempt keep `failed` and the class.
- **The attempts and the wait do not change.** `UnitRecord.goes_on` counts a lost round as it counted the outcome `none`: `roadmap.implement.continuations_per_item` more attempts, 30 minutes doubled up to 2 hours.
- **The stop names the class of the last round.** `last_failure` reads it from `fix_checks.failure` or from the unit record. The key `fix_checks.failure` is necessary, because the row judges the pull request before it reports the ended Job. At that time only the step knows the class. The text "the last fix changed nothing" stays for a round with no class, for which it is true.
- **`implement: retry` starts the count again and does not remove the unit.** The ended Job stays in the cluster for 24 hours, and its name comes from the number of the attempt. If the record goes, the next attempt has the number 1 again. The create then finds the ended Job (409), and no round runs. `counted_from` keeps the number of the last attempt, so the next Job has a new name and the unit has all its attempts. The end of the round in `fix_checks.key` and `fix_checks.result` goes. A test keeps the ended Jobs in the cluster and proves the new round.
- **After a retry, the row owns a draft with a failed check again.** The implement row leaves out an item whose draft has a failed or cancelled check, so no implement Job ends at the draft. Without an owner, the end of the last unit gives no stop and no comment. `_retried_draft` reads that cause: the pull request of the item, no stop, and a failed or cancelled check. It does not read the unit, so it also holds for a new head, which a person or the restarted unit pushes.
- **Only the result `yielded` keeps the draft from the row.** After a retry, `implement.result` says `stopped`, or it is empty or `skipped` after a stop of the kind `job`: that Job left no result. `yielded` says that the Job left the item to an agent or a person. The result is also empty while an implement Job runs or waits, but the row does nothing for an item whose Job has no report. The rule also holds after the rule `continue`, for the same cause.
- **A draft whose checks pass is not a delivery draft after a retry.** The implement Job takes it when its branch holds only commits of the App. A green draft with a commit by a person has no owner after a retry. That fault is also on the base and has its own issue.
- **A branch with a commit by a person gets a comment, and no Job and no stop.** The row creates no fix Job for such a branch (#11293). After a retry, the item stays Ready, and the one comment on the pull request says why no fix round runs and what the person can do. The row writes that comment again only for another branch or author. So this change adds no stop there. A check that no unit takes, such as a cancelled check, still stops the item once after each retry.
- **The caps of the step stay after a retry.** The caps on the repair rounds and on the failed heads count for the pull request and not for the unit. They are a safety limit, so a stop that came from a cap comes again.
- **Only the rule `retry` starts the count again.** The rule `continue` runs with no person, so with it a unit could run without a limit.
- **A record of an earlier release stays readable.** `failure` and `counted_from` have defaults, and a text that is no class gives no class.

## Rejected alternatives

- **Write the outcome `none` for a lost round.** Rejected: the alert `RoadmapFixChecksJobWithoutResult` reads `none`, and the metric and the result line would not be true.
- **Give the class `provider` only the next attempt.** Rejected: it is a second list of classes, and it can disagree with the table.
- **Clear `fix_checks.result` in the watch row after a lost round.** Rejected: the row judges the pull request before it reports the Job, so the item gets a stop first.
- **Give the draft back only while the head has a unit that the retry started again.** Rejected: a new head has a new unit, so after a push the item stayed Ready with a failed check and no stop.
- **Give each draft of `implement.pr` with a failed check to the row.** Rejected: it also takes a draft that the implement Job left to an agent (`implement.result` is `yielded`), and that item had no stop.
- **Give the draft back only while `implement.result` is `stopped`.** Rejected: after a retry of a stop of the kind `job`, the fix unit used all its attempts, and the item stayed Ready with no stop, no Job and no comment.
- **Set `implement.result` back to `drafted` in the clear.** Rejected: for the reviews, `_resumed` reads `drafted` as the end of a new implement Job, so the row starts the reviews before that Job ran.
- **Delete the ended Jobs when a person asks for a retry.** Rejected: the logs of the Jobs hold the cause of the stop.
- **Change the fix-conflict units also.** Rejected for this change: the conflict step does not report `failed` with a class whose action is `retry`. When the model gives no answer, it ends `stopped` with the class `conflict`, so the fault has a different cause in that step.
