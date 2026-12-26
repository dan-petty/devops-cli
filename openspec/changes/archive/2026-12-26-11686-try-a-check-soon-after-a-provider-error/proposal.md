# Proposal: #11686

## Why
A failed alternatives check holds its item for `roadmap.alternatives.retry_days` (3), whatever the cause (#11686). A failed call of the model provider says nothing about the item, and refine waits for the check, so one short outage stops the item for 3 days. `devops roadmap explain` says that the job is due, although no round takes the item.

## What Changes
- `src/devops_cli/roadmap/alternatives_retry.py` (new) holds the one rule of the delay: the wait of the class in `RETRY_AFTER` for the first 3 failures of the infrastructure in a row on one text, else `roadmap.alternatives.retry_days`.
- `select_items` and `fast_lane_due` in `src/devops_cli/roadmap/alternatives.py` use the rule. Both writers of a failure record its class and the count.
- `due_jobs` leaves the job `alternatives` out while the delay holds the item, and `devops roadmap explain` prints the time of the next try.
- `docs/roadmap/alternatives.md` states the two delays.

The change fits one pull request.

## Capabilities

### Modified Capabilities
- `roadmap-alternatives/selection`: the delay after a failed check depends on the failure class.
- `roadmap-due-jobs`: no alternatives check is due in the delay of a failed check.

## Impact
An item whose check failed on the infrastructure gets at most 3 more tries in the hours after it. A failure with no class, such as a refused reply or a failed read of deps.dev, keeps the delay of the setting.

## Feasibility
**Premise verdict:** holds.

- `_in_retry_delay`, `_eligibility_time` and `fast_lane_due` in `src/devops_cli/roadmap/alternatives.py` add `timedelta(days=retry_days)` to `alternatives.failed_at`, and no code reads the cause.
- `CheckFailure.failure_class` holds the class, and `_infra_cut` gives `infra=true` from `INFRA_CLASSES`. The job record does not hold the class.
- `_new_or_judged_jobs` in `src/devops_cli/roadmap/due.py` adds the job for each item with no check of its present text.

## Existing Tool Considered
`RETRY_AFTER` and `retry_after` in `src/devops_cli/roadmap/failure.py` hold the wait of each failure class for refine, stage and intake. The change uses them.
