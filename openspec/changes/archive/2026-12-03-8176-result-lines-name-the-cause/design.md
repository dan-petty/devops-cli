# Design

## Decisions

1. **The class of a failed Job with no result.** `_failure_of` gets the fact `failed` (the Job has
   the condition Failed). For an item that the report does not stop, a stop on record keeps its
   class, and a Job that failed with no `implement.result` gets `classify_failure` over its log and
   its pod end. The report still writes no stop and no comment for such an item. The second read
   of the item in `_report` uses the same function, so a Job whose item closes between the two
   reads keeps its class. The class goes where the class of a stop goes: the result line, the
   line `implement attempt:`, `devops_cli_service_implement_failures_total` and the gauge of
   failures in a row.
2. **The counts of the Job.** `_create` clears `implement.tools` and `implement.repair_rounds`
   in the claim write that records the new Job, beside `implement.result`. The report then reads
   only the marks that the runner of that Job wrote.
3. **The names of a failed refine check.** `failed_<n>` holds each failed part of a form check
   first, as before, then the value of each other `JobCheck` of the failure. The class stays
   `form_check` for a form check and `none` for each other check.
4. **A dry run of a fix Job.** `_log_reported_job` writes no line for the outcome `planned`. The
   Job annotation, the unit rules and `devops_cli_service_fix_checks_jobs_total` do not change.
   The contract page lists `planned` under the attempts that write no line.

## Rejected alternatives

- **Classify each Job that left no result, whatever its state.** `classify_failure` gives
  `ci_infra` when no rule matches (`src/devops_cli/roadmap/failure.py:419`). A Job that completed
  with no result on a closed item would then count as an infrastructure cut, and
  `test_the_job_of_an_item_that_closed_before_the_report_counts_once_and_stops_nothing`
  (`tests/roadmap/implement/test_roadmap_implement_submit.py:1986`) holds that it counts as
  `succeeded`.
- **Clear `implement.tools` in `prepare`.** `prepare` writes its marks after the claim check
  (`src/devops_cli/roadmap/implement/implement_phases.py:359` returns before the write at line
  374), so a Job that yields at its start, or that ends before `prepare`, would keep the counts of
  the earlier Job. That file also belongs to another item.
- **Read the tool counts only with a result of their run.** A filter in `_tool_stats` on the
  results `drafted` and `stopped` leaves the marks of the earlier Job in the record and puts a
  list of result words in the report. The watch row also writes the result `stopped` with no
  counts (`src/devops_cli/roadmap/watch_row.py:638`), so such a record would pass the counts of
  an earlier Job. The filter also leaves the repair rounds of a Job that ends before `prepare`.
- **One failure class for each refine check.** The taxonomy has 24 classes, and `ACTION_BY_CLASS`
  gives each class one default action of the implement job. A check such as `missing_source` has
  no such action.
- **One name that joins the checks.** `_NAME` of `src/devops_cli/roadmap/job_result.py:56` permits
  64 characters, and the 5 checks that are no form check take 83 characters when joined.
- **Add `planned` to the success results.** A dry run repairs nothing, so the 2 fix-conflict lines
  of the 7 days would both become successes of a job that pushed no branch.
- **Classify a fix-checks failure from the reason of its result line.** `_outcome` adds the last
  message of the agent to the reason
  (`src/devops_cli/roadmap/steps/fix_checks_phases.py:367`), and the classifier must not read that
  message (#3476). The typed class needs a field of `AgentOutcome`, outside this item (#8188).
