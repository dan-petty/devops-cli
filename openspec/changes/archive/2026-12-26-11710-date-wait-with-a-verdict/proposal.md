# Proposal

## Why

`devops roadmap explain <number>` gives two answers for a New item that waits for a recorded date and has a verdict of the alternatives check. The line `Due jobs:` names `refine`, and the line of the refine job says that the item waits until the date. In a repository with the alternatives check on, each item has a verdict before refine reads it, so the first line is wrong for each date wait (#11710).

## What Changes

- `_date_wait_active` of `src/devops_cli/roadmap/due.py` keeps the date wait when the record holds `alternatives.verdict`.

The output of `devops roadmap explain` changes, so the change carries a spec delta.

## Capabilities

**New Capabilities**: none.

**Modified Capabilities**:

- `roadmap-refine/waits` (`openspec/specs/roadmap-refine/waits/spec.md`): one ADDED requirement, "A verdict does not end a date wait".

## Impact

- Code: `src/devops_cli/roadmap/due.py`.
- Tests: `tests/roadmap/refine/test_roadmap_refine_wait_until.py`.
- No round changes. The sweep selects the items of refine with the rules of refine, and it kept the wait before too.
- Fits one pull request.

## Feasibility

**Premise verdict:** holds

- The round has no such exception. `_early_step_wait` in `src/devops_cli/roadmap/refine/refine.py` returns the date wait and does not read the verdict.
- A newer verdict needs no rule in the round, which the item asked to decide. A check runs again when the text of the item changes, when the last check is older than `roadmap.alternatives.recheck_days`, and when the ADRs change. A changed text also ends the date wait in `date_wait_end`. In the other two cases, and at the first check of an item, the date of the wait still holds, and refine reads the newer verdict on that date.
- The test `test_a_verdict_does_not_end_the_date_wait_in_the_due_jobs` fails on `main`: `due_jobs` returns `Job.REFINE` while `_still_waiting` returns the wait of the same item.

## Existing Tool Considered

None. The rule is a check of the roadmap Service on its own record.
