# Design

## Context

See `proposal.md` - Why. `is_lost` in `src/devops_cli/roadmap/fix_checks_row.py:225-228` returns true for every outcome `none`. The row classifies a Job with no result line from the end of its pod (`fix_checks_row.py:565-572`), so a pod killed for memory gives the outcome `none` with the class `oom`. `ACTION_BY_CLASS` (`src/devops_cli/roadmap/failure.py:167-197`) gives `oom` the action `raise_limit` and gives `ci_infra`, `network`, `provider`, `timeout`, `head_moved`, `form_check` and `unschedulable` the action `retry`.

Both fix rows use the same unit record and next-attempt path: `_record_unit` calls `is_lost` (`fix_checks_row.py:632`), `UnitRecord.goes_on` calls it (`:245-249`), and `_next_attempt` gates the next Job on `goes_on` (`:724-734`). The watch row stop comment already renders the failure class and the action left through `left_action` and `failure_lines` (`src/devops_cli/roadmap/watch_row.py:807-820`).

## Goals / Non-Goals

**Goals:**

- Stop a fix-checks or fix-conflict unit whose last round has the outcome `none` and a failure class whose action is not `retry`, in particular `oom`.
- Keep an outcome `none` with no class or with a `retry` class lost, including mode `plan` where no class is recorded.
- Keep `implement: retry` able to restart an ended OOM unit.
- Have the stop comment name the failure class and its action left.
- Keep the documents and alert description in step with the rule.

**Non-Goals:**

- Change the Job size, the memory ladder, or the wait and attempt cap.
- Change the alert expression or the counter labels.
- Add a separate comment on the pull request or change the comment text.
- Record failure classes in mode `plan`.

## Decisions

- **An outcome `none` reads `ACTION_BY_CLASS`.** `is_lost(outcome, failure)` returns `True` for `outcome == OUTCOME_NONE` only when `failure is None` or `ACTION_BY_CLASS[failure] is FailureAction.RETRY`. For the `failed` outcome the rule stays as before: lost only for a retry action.
  - Rejected: keep every outcome `none` lost. That is the present defect: a `none` Job with the class `oom` starts a second Job with the same memory limit (`fix_checks_row.py:225-228`, `failure.py:176`).
  - Rejected: end every outcome `none`. That breaks mode `plan`, where no unit record holds a class (`fix_checks_row.py:54-58`), and breaks recovery from `ci_infra` and `network`, whose action is `retry` (`failure.py:181,195`).
  - Rejected: name `FailureClass.OOM` in `is_lost`. That is a second list of classes and can disagree with `ACTION_BY_CLASS` (`failure.py:167-197`).
- **Both fix rows use the one rule.** No fix-conflict-specific predicate is added. `run_fix_conflict_round` passes its units through `_report` and `_starts`, the same helpers the fix-checks row uses (`fix_checks_row.py:632,724-734,832-870`).
  - Rejected: a separate rule for fix-conflict units. Both rows record the same `UnitRecord` outcome and class, so a separate predicate duplicates the decision and can drift.
- **The stop comment needs no new writer.** When an OOM unit ends, `unit_ended` becomes true and `_stop_unowned_draft` uses `last_failure` to take the class `oom`, then `left_action(FailureClass.OOM, None)` gives `raise_limit` and `failure_lines` prints both values (`watch_row.py:807-820`, `failure.py:541-573`). A probe prints `Failure class: \`oom\`.` and `Action left: \`raise_limit\`: raise the limit that the run went over.`
  - Rejected: post a new comment on the pull request. The watch row posts its stop comment on the item issue (`watch_row.py:811`), and the existing message already names the class and action left. A second comment would duplicate the stop report.
- **A reported Job waits for the next round.** `_next_attempt` returns no attempt for a unit with a Job that the same round reported. The round reads the unit record first and then reports the Job, so the record has no class yet. A Job whose first report came 30 minutes after its end got a second Job in that round, also with the class `oom`. The next round that judges the head reads the record: 3 minutes later for a conflict, and after the 30-minute wait of a failed head for a check.
  - Rejected: give the class of each report to `_last_try`. It has the same effect with about 30 more lines.
- **A stop for a conflict reads the unit record.** `_stop_cause` returned the class `conflict` for each conflict, so the stop of an OOM unit named the action `repair`. It now takes the class of the last fix-conflict round (`last_conflict_failure`), as `last_failure` does for a check.
- **Keep an absent class lost.** An item record of an earlier release, and every mode-`plan` attempt, has no failure class (`fix_checks_row.py:55-58,231-243`). Treating an absent class as lost keeps plan mode and old records as they are.
  - Rejected: treat an absent class as ended. That stops every mode-`plan` `none` round after one attempt and changes old records without evidence of the class.
- **Update the alert description and its fixture.** The rule `RoadmapFixChecksJobWithoutResult` says that a `none` result gets the next attempt (`k8s/devops/monitoring/prometheus-rules-values.yaml:141`), and its promtool fixtures pin that text. The change states the class condition there and updates the expected descriptions, so no operator reads a false promise.
  - Rejected: leave the alert text. The operator would still expect a next attempt for an OOM kill, which this change stops.

## Risks / Trade-offs

- **Other non-retry classes with no result line also end their unit.** A pod evicted for a volume limit classifies as `limit_reached` (`failure.py` `_evicted`), whose action is `raise_limit`; a pod end that classifies as `wait` also ends. That is the table's intent: a second Job on the same limits or the same input repeats the outcome. It is a trade-off of reading the table instead of naming only `oom`.
- **Mode `plan` still repeats an OOM Job.** The Service writes no item record in that mode, so the row cannot read the class (`fix_checks_row.py:54-58`). The issue and the proposed design keep this behavior (`is_lost(OUTCOME_NONE, None)` is true).
- **The stop comment is on the item issue.** The comment names the check and the draft pull request in its reason, and `docs/ROADMAP_WORKFLOW.md` describes it as the stop comment of the item. No pull request comment is added.

## Rejected alternatives

- **Treat every outcome `none` as lost** (the present code). Evidence: `src/devops_cli/roadmap/fix_checks_row.py:225-228` returns true before `failure` is read, and the reproduction line prints `True True`; `src/devops_cli/roadmap/failure.py:176` gives `oom` the action `raise_limit`.
- **Treat every outcome `none` as ended.** Evidence: `src/devops_cli/roadmap/fix_checks_row.py:54-58` says mode `plan` keeps no class, and `failure.py:181,195` gives `ci_infra` and `network` the action `retry`, so a lost round would lose its next attempt.
- **Special-case `FailureClass.OOM` in `is_lost`.** Evidence: `ACTION_BY_CLASS` at `src/devops_cli/roadmap/failure.py:167-197` is the one class-to-action table; a special case adds a second list that can disagree.
- **Add a pull request stop comment for OOM stops.** Evidence: `src/devops_cli/roadmap/watch_row.py:811,816-820` posts the item stop comment and already formats `Failure class` and `Action left` from `failure_lines`; the probe output holds `oom` and `raise_limit`.
