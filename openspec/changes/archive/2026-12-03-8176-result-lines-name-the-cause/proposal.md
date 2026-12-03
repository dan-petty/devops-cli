# Proposal: result lines hide the cause of three kinds of attempts

## Why

#8176: the job grade reads the `roadmap job result:` lines, and its purpose is to show the leading
failure modes of each job. Three kinds of attempts write a line that hides the cause:

- An implement Job that failed with no result on an item that the report does not stop writes
  `class=none infra=false`. The Job of item #8128 was killed for its memory after its pull request
  merged, so the item was closed, and the grade counted the kill as a failure of the agent. The
  line also held the tool counts of an earlier Job of the item.
- A refine round whose job failed on a check that is no form check writes `class=none` and no
  name. In 7 days, 54 of the 82 refine failure lines were of this kind.
- A fix Job of mode `plan` ends with `planned`, which the line gives as `success=false`. Mode
  `plan` writes no unit record, so the same unit wrote one failed line each day.

## What Changes

- The implement report gives a Job that failed and left no result the class of its pod end and
  its log, also when it stops nothing: the item is closed, claimed, or in another Status.
- The write that records a new implement Job clears the tool counts and the repair rounds of an
  earlier Job, so the line of a Job holds only the counts that its own runner recorded.
- The refine line names each failed check of a job failure in the names `failed_<n>`. A form check
  keeps its class and its parts. Each other check gives its name and keeps `class=none`.
- The watch row writes no result line for a fix-checks or fix-conflict Job that ended `planned`. It
  still writes the outcome on the Job and counts it.
- `docs/roadmap/job-success.md` states each rule and gets a row for `fix_conflict`.

The result line is the input of the dashboard and of `devops roadmap eval grades`, which a consumer
observes, so the change carries a spec delta. The first fields of the line, up to `infra=`, keep
their order. The change changes no behaviour of a job and adds no gate.

The failure class of a fix-checks Job that ended with a result line is not in this change (#8188):
the class of the agent run is dropped in files outside this item.

## Capabilities

- `roadmap-service-logs`
- `roadmap-fix-checks`
- `roadmap-implement-job/stops`
- `roadmap-implement-job/record`

## Impact

The 7-day ratio of `implement` leaves a killed Job of a closed item out of `p` and counts it in
the infrastructure share. A failed implement Job with no result on an item that the report does
not stop now adds 1 to `devops_cli_service_implement_failures_total` and to the consecutive
failures gauge, where it counted as a delivered item before. The lines of `fix_checks` and
`fix_conflict` hold no `planned` attempt. A LogQL query reads the failed refine check from
`failed_1`. The change fits one pull request.

## Feasibility

Confirmed on 2026-12-03 against `origin/main` (ac9554081) and the result lines of 7 days in Loki:

- Implement: the line of 2026-12-03 06:45Z for item #8128 is `result=stopped success=false
  class=none infra=false ... tool_calls=37 tool_errors=2`, while the pod of the Job shows the
  container `agent` with exit 137 and the reason `OOMKilled`. `_failure_of` in
  `src/devops_cli/roadmap/implement/implement_submit.py` reads the pod end only when the report
  stops the item, and `_settles_as_stop` is false for a closed item. A new test gives the same
  line on the base.
- Refine: `_form_check_line` in `src/devops_cli/roadmap/refine/refine.py` returns no class and no
  name for a failure with no form check. `JobCheck` has 8 values, 3 of them form checks (probe:
  `len(JobCheck)` gives 8).
- Fix Jobs: the lines of danielpetty.com item #115 on 2026-12-01 01:29Z and 2026-12-02 01:31Z are
  `job=fix_conflict ... result=planned success=false class=none infra=false`. `_run_fix_round` in
  `src/devops_cli/roadmap/fix_checks_row.py` gives the store to the report only in mode `on`.
- `docs/roadmap/job-success.md` gives `oom` as an infrastructure class and has no row for
  `fix_conflict` (`grep -c 'fix_conflict'` gave 1, the list of the jobs).

## Existing Tool Considered

Kubernetes gives the end of a container in the status of its pod (`state.terminated.exitCode` and
`reason`, such as `OOMKilled`), and Loki reads a name of a line with the LogQL `regexp` and
`pattern` parsers. The change uses both through the code that already reads them:
`classify_failure` of `src/devops_cli/roadmap/failure.py` for the pod end, and the names of
`log_job_result` for the failed checks. It builds no classifier and no parser, and it deletes no
internal code.
