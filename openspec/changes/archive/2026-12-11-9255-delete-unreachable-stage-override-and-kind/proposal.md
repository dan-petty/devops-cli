# Proposal: #9255

## Why
Two pieces of stage code are not reachable. The argument `named` of the stage selection overruled the hold, the failure wait, the rejected plan, the recorded split and the limit on Planned items for an item that a person named with `--item`. `devops roadmap stage` has no `--item` now, and the only product caller, `read_stage_round` through the stage Job, passed `named=False`. Only tests passed `named=True`. The premise kind `MISSING_CHECK` and its scan of plan texts are gone, and nothing creates the kind.

## What Changes
- Delete `named` from `_Judge.reason`, `_named_item`, `select_stageable`, `read_stage_selection`, `read_stage_round` and the test helper `stage_plan`. The selection of a Job item keeps every rule of the round.
- Delete `PremiseKind` and the field `kind` of `FalsePremise`, the messages `stage_returned_claim` and `stage_returned_claim_line`, and the paragraph of the `stage_probe.py` docstring that describes the scan.
- Delete the 6 tests that exist only for a named item.

## Capabilities
None. No spec text names the override or the kind.

## Impact
No behavior change for a product caller. The stage Job and the Service row passed `named=False`, and no code creates a `MISSING_CHECK` premise.

## Feasibility
`git grep -n "named=" -- src/devops_cli/roadmap/stage` and `git grep -n "MISSING_CHECK" -- src` find no match after the change. `uv run pytest tests/roadmap tests/lang tests/docs` passes (6822 tests).

## Existing Tool Considered
No tool covers this. `vulture` does not find a name that a test passes, so the search was by hand with `git grep`.
