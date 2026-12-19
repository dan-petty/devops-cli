# Proposal: #10605

## Why
The alternatives check records an ADR conflict when the quote is in the item and the option is in the ADR, and it does not check that the item asks for the rejected option. The gate of #9028 found 5 of 7 recorded conflicts false. ADR 0044 allows a new decision point only in shadow mode first.

## What Changes
- A decision point `alternatives.adr_conflict_asked` with one question, `asks_rejected_option`, in the registry, in the table and in cuts file `adr_conflict_asked_cuts.json`. It defaults to the mode `shadow`.
- The check asks the point about each confirmed conflict. The decision record and the count are the only effect: the conflict is recorded for each band.

## Capabilities
- `adr-conflict-decision-point` (new).

## Impact
One decision model call for each confirmed conflict when `ai.decision_model` is set. The registry holds 104 series, under the cap of 128.

## Feasibility
`brain.reference_relevance` is the pattern.

## Existing Tool Considered
The decision-point registry of ADR 0044. No new tool.
