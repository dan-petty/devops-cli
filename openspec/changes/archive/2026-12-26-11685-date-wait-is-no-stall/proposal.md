# Proposal: #11685

## Why
Refine records a date in `refine.wait_until` and leaves the item alone until then (#8936). `is_stalled` does not read the date (#11685). So `devops_cli_roadmap_stalled_items` counts the item from the second day of its wait, and `RoadmapServiceItemStuck` fires for it. The wait can be months, and nobody can clear the alert.

## What Changes
- `src/devops_cli/roadmap/phase.py`: `date_wait_end` gives the end of the wait for a date that refine recorded for the present text of an item. `is_stalled` starts the age of such an item at that date.
- `src/devops_cli/roadmap/due.py`: the check of the active date wait uses `date_wait_end`, so one function reads the record.
- The description of the metric, the description of the alert and the documents state the rule.

The change fits one pull request.

## Capabilities

### Modified Capabilities
- `roadmap-phases`: an item that waits for a recorded date is not stalled before one stall time after that date.

## Impact
The metric, `devops roadmap inbox --kind stalled` and the alert count fewer items. The parked count does not change, because only a Ready or Planned item is parked.

## Feasibility
**Premise verdict:** holds.

- `is_stalled` in `src/devops_cli/roadmap/phase.py` reads the phase age, the running units, the claim and the person cause, and no `refine.wait_until`.
- On 2026-12-26 two open items of one repository of `service.repos` have `refine.next_step` = `date` with an end 8 and 20 days ahead, and no claim.
- `_early_step_wait` in `src/devops_cli/roadmap/refine/refine.py` keeps the date wait of an item that has a verdict of the alternatives check. `_date_wait_active` in `due.py` gives no active wait for such an item. So `is_stalled` cannot call that check, as the issue proposes: with the alternatives check on, each item has a verdict before refine reads it.

## Existing Tool Considered
None. The rule is a check of the roadmap Service on its own record.
