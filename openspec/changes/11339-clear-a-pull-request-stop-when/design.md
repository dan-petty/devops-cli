# Design

## Context

See proposal.md for the motivation. `clear_stops` receives the store, the `PlannedChanges` value
and the limits (`src/devops_cli/roadmap/stop_clear.py:247-256`). It keeps the stops that
`is_service_stop` accepts, decides a rule from the cached item and the comments
(`src/devops_cli/roadmap/stop_clear.py:85-97`, `:159-164`), reads the issue again only when a rule
holds, and writes the derived Status and one comment (`src/devops_cli/roadmap/stop_clear.py:211-244`).

Three existing facts shape the design:

- The watch row writes the stop step as the display name
  `texts.implement_step_names[ImplementStep.PULL_REQUEST]` in `implement.stopped`
  (`src/devops_cli/roadmap/watch_row.py:808`, `:836`). The runner uses the same name
  (`src/devops_cli/roadmap/implement/implement_report.py:355`).
- `stage.pr` names the plan pull request (`src/devops_cli/roadmap/stores/store.py:318-319`).
  The implement job writes `implement.pr` only when the pull request is not the plan pull request
  (`src/devops_cli/roadmap/implement/implement_phases.py:383-394`;
  `src/devops_cli/roadmap/implement/implement_report.py:139-140`, `:242-250`, `:363-364`). A plan
  branch that is also the implement branch records both keys with the same number
  (`tests/roadmap/test_roadmap_watch_row.py:2132-2146`).
- `plan_merged(item, planned)` answers whether the change folder of the item is on the default
  branch, active or archived, from the value that the pass already holds
  (`src/devops_cli/roadmap/status_sync.py:195-197`).

## Goals / Non-Goals

**Goals:**

- Clear a stop at `pull request` when the plan of the item merged and the stop belongs to the plan
  pull request.
- Keep a stop of a separate delivery pull request, a stop at another step, and a stop that
  `is_service_stop` refuses.
- Use the existing clear path, its fresh read and its one-comment rule.

**Non-Goals:**

- Change the Status sweep (`sync_statuses`), which still writes only Ready and Planned items
  (`src/devops_cli/roadmap/status_sync.py:25-29`).
- Change the `retry` or `continue` conditions, the continuation limit or the fix-checks marks of a
  retry.
- Read a pull request, a check or a repository directory for the new rule.

## Decisions

### Decide the merged rule from the cached record and the plans

Add a decision function for the merged rule in `src/devops_cli/roadmap/stop_clear.py` and call it
from `_rule` after `retry` and `continue`. The order changes no result: a retry wins over every
rule; `continue` matches only the step `job`; the merged rule matches only the step `pull request`.
The decision uses only `item.job_record`, `MESSAGES.roadmap.implement_step_names` and
`plan_merged(item, planned)`. It sends no request. `_clear_one` keeps its present order: the cached
decision first, then the fresh read, then the decision again on the fresh item. A stop that no rule
accepts returns before the fresh read (`src/devops_cli/roadmap/stop_clear.py:224-230`).

### Identify the plan pull request from `stage.pr`, `implement.pr` and `implement.stop_step`

The record does not hold a separate stop pull request key. The rule therefore reads the pull
requests that the record already holds. It accepts the stop when all these hold:

1. `implement.stopped` equals the display name of `ImplementStep.PULL_REQUEST` (`pull request`).
2. `stage.pr` is on record and is a decimal number.
3. `implement.pr` is absent, or its value equals `stage.pr`.
4. `implement.stop_step` is absent.
5. `plan_merged(item, planned)` is true.

Condition 3 rejects a separate delivery pull request: a delivery stop after the plan merged has a
different `implement.pr` (`src/devops_cli/roadmap/implement/implement_report.py:242-250`). The rule
takes the plan pull request number from `stage.pr` for its comment. A record with no `stage.pr`
keeps its stop.

Condition 4 rejects a stop of a runner Job. A delivery run can stop at `pull request` before its
draft exists: `prepare` writes no `implement.pr` for a Planned item
(`src/devops_cli/roadmap/implement/implement_phases.py:383-394`), and `_body` raises a stop with the
step `ImplementStep.PULL_REQUEST` before the push (`implement_phases.py:716-732`). The record of that
stop holds `stage.pr` and no `implement.pr`, as the stop of a plan pull request does. Without
condition 4, the rule clears that stop, the next round makes a new Job, and the Job stops at the same
place, with no limit. The record holds the difference: only the runner writes `implement.stop_step`
(`src/devops_cli/roadmap/implement/implement_report.py:355-356`), the watch row writes a stop without
it (`src/devops_cli/roadmap/watch_row.py:832-842`), and each clear removes it.

### Use the present clear path and comment

The merged decision carries the plan pull request number. `_clear_one` calls `write_status` with
`StatusFacts(plan_merged=plan_merged(current, planned))`, and its marks remove `implement.stopped`,
the stop step, the stop error, the failure class, the action left and the check, as every clear
does (`src/devops_cli/roadmap/stop_clear.py:193-207`). The derived Status is Planned because
`derive_status` reads the merged plan after the stop is removed
(`src/devops_cli/roadmap/status_sync.py:103-121`).

The marks of the merged rule do not call `restart_marks`. Only the rule `retry` restarts the
fix-checks units of a head (`docs/ROADMAP_WORKFLOW.md:246`); the plan pull request is merged when
the merged rule runs, so those units belong to a closed pull request and stay as they are. Split
the `_marks` branch so only `retry` merges `restart_marks` and `continue` writes the continuation
count.

Add the comment template `stop_clear_merged` next to the other clear templates in
`src/devops_cli/lang/en/messages.py:4077-4091`. It starts with the marker, names the stop step, the
rule value, the plan pull request number and the new Status. The module text of
`src/devops_cli/roadmap/stop_clear.py` names the three rules and keeps the word `digest` out, as the
stops specification requires.

### Prove the behavior offline

Extend `tests/roadmap/test_roadmap_stop_clear.py` with the fake store. Update the source and member
list test at `tests/roadmap/test_roadmap_stop_clear.py:113-130` to the three rules. Add cases for a
cleared plan pull request stop, no change folder, a separate delivery pull request, a stop of a runner
Job with no delivery draft, another step, a
claimed item, a held Job, a person-set Blocked label and a stop that sends no fresh read. The fake
store records item and issue reads in `store.reads` (`tests/support/fakes/roadmap_store.py:1105-1117`),
so the no-request case asserts that list stays empty and records no write.

### Say which clear of a provider stop is forbidden

The living requirement `A new runner image clears no stop` says that the pass clears no stop of class
`provider` when the item records a Job digest. Its reason is the old rule `digest`, which cleared a
stop because of a new image. The rule `retry` clears a stop of each class today, and `merged` reads no
class, because the class belongs to a draft that is merged. So the delta names the digest as the
forbidden cause and keeps the scenario for a stop at another step.

## Rejected alternatives

- **Keep the manual `implement: retry` comment.** The `retry` rule already clears the stop
  (`docs/ROADMAP_WORKFLOW.md:246`), but it needs a person or a session at each merge. The body of
  #11339 records three items with a merged plan that stayed Blocked, and two of them waited about
  2 hours for the comment. The same body records 2 implement Jobs in 12 hours, so the wait takes a
  large part of the work that the Service can do.
- **Let the `watch` row write the Status at the merge event.** The status sweep writes no Status
  for a Blocked item (`src/devops_cli/roadmap/status_sync.py:25-29`), and the watch stop writes
  Blocked from the draft (`src/devops_cli/roadmap/watch_row.py:789-842`). A second writer at the
  merge would give the Status a second place that clears a stop, and a lost webhook would leave
  the item Blocked as #11339 describes. The clear pass runs before the plan of each round of row
  `implement` (`src/devops_cli/roadmap/stop_clear.py:4-25`), so the rule belongs there.

## Risks / Trade-offs

- **A record with no `stage.pr` keeps its stop.** A stop that cannot be attributed to a plan pull
  request needs a retry. The rule is conservative: it clears no stop that it cannot prove is the
  plan pull request.
- **A runner stop on a pull request that is both the plan and the delivery keeps its stop.** The
  runner wrote `implement.stop_step`, so the item waits for a retry as today. The run itself failed
  there, and a merge of the plan does not show that its cause is gone.
- **An old `implement.pr` equal to `stage.pr` passes.** The two keys with one number mean one pull
  request is both the plan and the delivery (`tests/roadmap/test_roadmap_watch_row.py:2132-2146`);
  clearing that stop after the merge is correct.
- **The plan pull request number can be stale after an archive.** The rule also requires
  `plan_merged`, so a stale plan record with no change folder on the default branch clears nothing.

## Migration Plan

No data migration. On the next round of row `implement`, an existing stop at `pull request` whose
plan pull request merged and whose change folder is on the default branch is cleared, the item gets
the derived Status Planned and one comment. Reverting removes the rule; a Blocked item then waits
for a retry as before.

## Open Questions

None.
