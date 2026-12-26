# Design

## Context

See proposal.md for the motivation. The two paths that derive the Status of an Item from its open
pull requests are `released_facts` (`src/devops_cli/roadmap/claim.py:168-187`), which
`apply_claim` calls after it clears an `owner/agent` claim (`claim.py:209-213`), and
`_work_is_open` (`src/devops_cli/roadmap/status_sync.py:275-283`), which `_sync_one` calls for
each candidate of the sweep (`status_sync.py:286-301`). Only the second knows the plan draft.

Facts of the code that shape the design:

- The plan of an Item is the pull request whose number is `stage.pr` and whose head branch is
  `stage.branch` (`recorded_plan`, `src/devops_cli/roadmap/stores/store.py:1531-1546`). A number
  with no branch that names the Item gives `None`.
- A staged Item can deliver on its plan pull request, so the record holds `stage.pr` and
  `implement.pr` with one number (`tests/roadmap/test_roadmap_watch_row.py:2124-2146`). The
  implement job records `implement.pr` when the pull request does not carry a stage-plan title
  (`src/devops_cli/roadmap/implement/implement_phases.py:382-394`,
  `src/devops_cli/roadmap/implement/implement_report.py:139-140`, `:242-250`).
- An Item holds In Review while its pull request is ready for review: `devops pr ready` sets it
  from the pull request that closes the Item (`src/devops_cli/roadmap/pull_status.py:65-84`), and
  the implement report sets it when the Job ends at its draft
  (`implement_report.py:246-254`). A person who marks the plan draft ready puts the Item in In
  Review in the same way.
- The sweep owns an open Item in In Progress or In Review whose label equals the Status that a job
  last recorded, with no owner and no running Job (`status_sync.py:215-227`). It reads the open
  pull requests when any candidate is in one of those two Statuses (`:315-317`), and it drops a
  stop of the record for such an Item (`facts_of`, `:230-244`).
- An agent claim records the Status that it replaced under `claim.replaced_status`
  (`src/devops_cli/roadmap/pull_status.py:99-104`), and a release keeps that key
  (`claim.py:202-207`), so without a clear the next claim reads the value of an earlier one. `released_facts` reads it for `plan_merged` and `needs_refine`
  (`claim.py:177-181`).
- `set_claimed_status` sets In Progress only from no Status, New, Ready or Planned
  (`pull_status.py:38-46`, `:97`), so the Status of a claimed Item is In Progress at the release.

## Goals / Non-Goals

**Goals:**

- One function decides whether an open pull request works on an Item, and both the release of a
  claim and the Status sweep call it.
- A release of a staged Item writes Ready, or Planned when `claim.replaced_status` is Planned.
- The sweep returns an unowned In Progress Item with no running Job and only its recorded plan
  draft open to Ready or Planned.
- An Item in In Review whose only open pull request is its recorded plan draft keeps In Review,
  an Item in In Progress whose implement run works or delivered on the plan branch keeps In
  Progress, and a Ready or
  Planned Item keeps its Status after an implement run that ended on the plan branch.

**Non-Goals:**

- Change `_service_work_block` (`claim.py:123-134`), which asks whether Service work exists on an
  Item that an agent claims from the Service (#8345).
- Change how the stage job opens the plan draft, how the watch row marks it ready, or which Items
  the row `implement` takes.
- Change the replaced-Status rule of the release: Planned when `claim.replaced_status` is Planned,
  New when it is New with no Job and no open work, Ready otherwise (`claim.py:177-181`).

## Decisions

### One work rule, `status_sync.work_is_open`

Rename `_work_is_open` to `work_is_open`, add the keyword `status` (the Status to judge by, when it
is not the present one), and add the name to `__all__` of `src/devops_cli/roadmap/status_sync.py`. The rule reports that an open pull
request of `pulls` works on the Item when its branch names the Item
(`issue_of_branch(pull.head_ref) == item.number`) and the pull is not the recorded plan draft
(`recorded_plan(item)`, `RecordedPlan.is_pull`).

Drop the Status gate at `status_sync.py:278`, and add one condition in its place: the recorded
plan draft counts as work on the Item when either of these holds:

1. the Item holds In Review, so the pull request is one that the Item waits for a review of;
2. the Item holds In Progress and `implement.branch` (`ImplementRecordKey.BRANCH`) is the branch of
   the plan, and `implement.result` is empty or `drafted`, so the last implement run delivers on the
   plan pull request. `prepare` records that branch and clears the result, also in a run that a
   person starts with `devops roadmap implement --item`, which has no owner and records no
   `implement.pr` before its report. A run that ended with `stopped`, `yielded` or `skipped`
   delivered nothing, and the record keeps its branch.

The Status is a part of the second condition because the record keeps `implement.branch` and
`implement.pr` after a stop. After `implement: retry` the Item is Ready and waits for its next Job:
without the Status, the sweep moves it to In Progress, and no row takes it.

For every other Status the recorded plan draft is no work on the Item.

The two conditions keep the two real cases that the gate kept by accident: the In Review test of
#11405 (`tests/roadmap/test_roadmap_status_sync.py:746-776`), and a staged Item that delivers on
its plan pull request (`src/devops_cli/roadmap/watch_row.py:736-744`). The clause uses only
the Status, `item.job_record` and `recorded_plan(item)`, so it sends no request. `claim.py`
already imports from `status_sync` (`claim.py:42`), so the move makes no import cycle.

`_sync_one` keeps its call to the rule and its fresh read for a Ready or Planned Item whose open
pull request appeared after the listing (`status_sync.py:293-298`); the stage job records a plan
draft on a Ready Item, which is the case that the fresh read covers. A plan draft that the stage
job records after the listing of an In Progress Item is no work either way, so the next round
decides it with the same result.

Update the module text of `status_sync.py` at `:28-30`: the recorded plan pull request of an Item
that waits for its implement Job is no work on the Item, it is work on an Item in In Review and on
an Item in In Progress whose implement run works or delivered on the plan branch, and the sweep returns a stuck In
Progress Item to Ready or Planned.

### `released_facts` calls the shared rule

Replace the `pull_open` expression of `released_facts` (`claim.py:180`) with
`work_is_open(item, store.open_pulls(), status=replaced)`, and import `work_is_open` from
`status_sync` in the existing import (`claim.py:42`). A claimed Item holds In Progress, so its
present Status does not say whether it waited for a Job before the claim; `claim.replaced_status`
says it. When the claim replaced no Status, the Item was In Progress before, and the rule judges by
that. `apply_claim` clears the key for a new agent claim, because a release keeps it and a claim of
an Item in In Progress records none: an old value would be read as the Status of the new claim. The other facts of `released_facts` stay as they are.

The Item that `apply_claim` passes to `released_facts` is the Item read after the owner write
(`claim.py:210-211`), so its record holds `stage.pr` and `stage.branch` of the stage job. A staged
Item therefore enters the rule with its plan draft excluded and writes Ready, or Planned when
`claim.replaced_status` is Planned and no other work is open. An open pull request whose branch
names the Item and that is not the recorded plan draft gives In Progress as today, and so does a
Job that holds the Item. `needs_refine` keeps its condition `replaced == New` with no Job and no
open work, so a staged Item that was New before a claim no longer counts its plan draft as work
either.

### The sweep repairs a stuck In Progress Item

No change to `sync_statuses`, `sync_status` or `owns_sync_status` is necessary. For an In Progress
Item with the job-recorded Status, no owner and no running Job, the sweep already reads the open
pull requests (`status_sync.py:315-317`). With the shared rule reporting no work on the Item,
`sync_status` derives Ready, or Planned when `plan_merged(item, planned)` holds, from the facts of
`facts_of` (`:230-244`), reads the issue again (`:261-263`) and writes the label with
`write_status` (`:264`). The In Progress label of such an Item is the Status that
`set_claimed_status` wrote and the record holds, so `owns_sync_status` accepts it.
`facts_of` drops a stop of the record for a delivery Status (`:234-238`), so a stop that a record
keeps from an earlier run does not hold the Item in Blocked.

### Prove the behavior offline

The tests double no process edge: the release tests run on the two store adapters through `World`
(`tests/roadmap/test_roadmap_claim.py:42-124`), and the sweep tests on `InMemoryRoadmapStore`
with `PlannedChanges`.

- In `tests/roadmap/test_roadmap_claim.py`, extend `test_a_release_restores_the_status_of_an_agent_claim`
  (`:326-409`) or add a test beside it for a staged Item: a Ready Item with an open plan draft
  recorded in `stage.pr` and `stage.branch`, claimed by an agent and set In Progress with
  `set_claimed_status`, released, gives no owner and `status/ready`, and `require_startable`
  passes. A second case: the same Item with `claim.replaced_status` Planned gives `status/planned`.
  A third: the same staged Item with a second open pull request whose branch names the Item gives
  `status/in-progress`. A fourth: the staged Ready Item whose Job stopped on the plan
  branch gives `status/ready`. One test each: an Item that was In Progress on its plan branch before
  the claim keeps In Progress, an Item whose run yielded to the claim goes back to Ready, and a stale
  `claim.replaced_status` has no effect.
- In `tests/roadmap/test_roadmap_status_sync.py`, add a test for an unowned In Progress Item whose
  record names its open plan draft: the sweep writes Ready, and with its change folder in
  `planned` it writes Planned. Add a case whose `implement.branch` is the plan branch: the
  sweep leaves In Progress for an empty or `drafted` result, and writes Ready for the three other
  results. Add a Ready and a Planned Item with that record: the sweep leaves both. Keep `test_a_sweep_leaves_a_staged_item_whose_plan_draft_is_open`
  (`:746-776`) unchanged; it asserts that the In Review Item keeps In Review.

## Rejected alternatives

- **Remove the Status gate from `_work_is_open` and exclude the plan draft in every Status (the
  proposed design of the refine comment on #11547).** Two proofs reject it.
  `tests/roadmap/test_roadmap_status_sync.py:746-776` asserts that an In Review Item whose only
  open pull request is its recorded plan draft stays In Review; with the gate gone `_work_is_open`
  returns False, `sync_status` derives Ready (`status_sync.py:247-264` with `facts_of` `:234-238`)
  and writes the label, so that test fails and a staged delivery draft in review falls back to
  Ready. And a staged Item delivers on its plan pull request
  (`src/devops_cli/roadmap/watch_row.py:736-744`,
  `tests/roadmap/test_roadmap_watch_row.py:2124-2146`), so an open delivery pull request would
  fall back to Ready, and the row `implement` would take the Item again
  (`src/devops_cli/roadmap/implement/implement_outside.py:36`, `:118`).
- **Add a second plan-draft check inside `released_facts` and keep the gate of `_work_is_open`.**
  This duplicates one rule in two places, and the sweep still counts the plan draft for an Item in
  In Progress (`status_sync.py:278`), which leaves the stuck Item that #11547 reports for the
  sweep to miss.
- **Pass the replaced Status into a release-only override.** The release writes the right label
  and the sweep still counts the plan draft as work on an Item in In Progress, so the record that
  #11547 reports stays In Progress for every round after the release.

## Risks / Trade-offs

- **An In Progress Item whose open delivery pull request is its recorded plan draft, and whose
  record names no `implement.branch`, goes back to Ready.** This covers a delivery pull request that a
  person opened by hand on the plan branch with `devops pr create`, which sets In Progress
  (`src/devops_cli/roadmap/pull_status.py:65-84`) and records no `implement.branch`. The row
  `implement` then takes the Item, and the implement job updates the open pull request of the
  branch instead of opening a second one (`src/devops_cli/roadmap/implement/implement_phases.py:812-845`
  passes `lookup_existing=found is not None`), and `_check_refusals`
  (`src/devops_cli/roadmap/steps/open.py:171-180`) refuses a second pull request on another
  branch. The window is the round after the release or after the open, and no work is lost.
- **The sweep writes Ready for an Item whose claim was released and whose plan draft is open, and
  the row `implement` may start at once.** That is the result that #11547 asks for: the Item is
  staged and waits for its implement Job.
- **The rule reads `recorded_plan` for every candidate of the sweep, not only for Ready and
  Planned Items.** `recorded_plan` reads two keys of the record and calls `issue_of_branch` on a
  string (`src/devops_cli/roadmap/stores/store.py:1542-1546`), so it sends no request and the
  sweep makes no new call.

## Migration Plan

No data migration. The next round of the sweep returns each stuck In Progress Item whose only open
pull request is its recorded plan draft to Ready or Planned. An Item whose last run on the plan
branch ended with no result, such as a killed run that a person started, keeps In Progress: the
record does not tell it from a run that still works, so an agent sets its label. A release writes the restored
Status on the command. Reverting removes the clause of the rule, and a release of a staged Item
leaves the Item In Progress again.

## Open Questions

None.
