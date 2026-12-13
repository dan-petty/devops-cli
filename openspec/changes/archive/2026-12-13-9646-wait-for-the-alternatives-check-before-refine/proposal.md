# Proposal: #9646

## Why
`due_jobs` makes the refine job and the alternatives job due in one pass for a New item that holds no check. The refine round then makes its whole proposal, runs the form checks and ends with the step `alternatives`, because the check is not recorded yet. The next round reads the check. Between 2026-12-11 and 2026-12-13, 22 refine result lines ended with `result=alternatives`. They cover 18 items, 6.8M tokens and about 6,700 s. Two items hold 5.7M of these tokens. The result line counts as a success, so no failure rate shows the cost.

## What Changes
- A refine round starts with an early return and no model call. When the alternatives check is on for the repository and the item holds no recorded check, the round returns the step `alternatives`. It uses the same `recorded_check` and `alternatives_gate` as the rest of refine.
- The early return writes the wait comment once and records the step. It leaves the body and the section of the item as they are.
- `docs/roadmap/refine.md` names the wait.
- Refine tests that checked other behavior on an item with no check now record a check or use a private repository.

## Capabilities
- Modified: `roadmap-refine/alternatives` (the wait for a verdict).
- Modified: `roadmap-job-grades` (the scenario of the ready proposal that waits on the verdict).

## Impact
- An item with no check waits for the check before refine reads its context. An item whose proposal has open questions, a split or a blocker waits for the check first, and refine finds these after the check.
- The first blind round of each affected item no longer runs. This saves about 2% of the refine tokens in the usual case, and several million tokens on an outlier.
- The order of `due_jobs` and `DueSubject` do not change.
- A concurrent second run on the same item makes no model call and writes no second comment once the record holds the wait. This change does not add a lock. The cause of the two lines seconds apart (#9555, #9568, #9613, #9436) is not known from the source, so this change does not claim to remove them. It makes the second run cost no tokens.

## Feasibility
Checked against `src/devops_cli/roadmap/refine/refine.py` and `src/devops_cli/roadmap/due.py`:
- `due.py` `_new_or_judged_jobs` adds `Job.ALTERNATIVES` when `alternatives.body_hash` differs from the outside hash, and adds `Job.REFINE` for a New item, in one set.
- Before this change, `refine_one_item` waited on the check only after the proposal. The early return makes that late wait unreachable, because both read the same body and job record, so this change removes it. `alternatives_gate` stays in `alternatives_wait`.
- `_early_step_wait` already keeps an item on the recorded step `alternatives` until `recorded_check` returns a check, so the wait has no new end condition.
- `plan_alternatives` uses the same `web_search_of(store).on` and returns when it is off, so "check on" means the same in both jobs.
- A failed check writes only `alternatives.failed_at` and an error class (`alternatives.py` around line 2185), no `body_hash`, so the job stays due and `select_items` takes the item again after `retry_days`.

## Existing Tool Considered
None. The change is a 20-line early return on existing functions. No open tool schedules the jobs of this project.
