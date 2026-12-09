# Proposal: #9167

## Why
The poll row frees a refine, intake or alternatives check-out while a round of the Service still holds it. Each freed unit writes a false `result=gone` failure line: about 150 in 48 hours. These jobs run inside the Service and have no Job or pod, so `_classify_no_job` returned `gone` at once.

## What Changes
`recover_checkouts` frees a refine, intake or alternatives unit with no Job and no pod only after its deadline has passed. Stage and implement units keep the rule that a missing Job frees the unit at once.

## Capabilities
Modifies `roadmap-checkout-recovery`: the requirement "Poll frees stale units and keeps active or claimed items" and its scenario "Gone unit freed by poll", and adds the scenario "In-process unit kept until its deadline".

## Impact
The refine, intake and alternatives grades no longer count a freed live round as a failure. After a Service restart, an orphaned unit stays held up to its deadline (30 minutes by default) and its item waits that long.

## Feasibility
Loki lines of 2026-12-08: for item #6596 each `gone` line comes 3 to 6 minutes before the end of a round that ran 600 to 700 seconds. A test shows the old code freeing a live unit at once, and the new code freeing it after its deadline.

## Existing Tool Considered
None. The change is one condition in the check-out protocol of this repository.
