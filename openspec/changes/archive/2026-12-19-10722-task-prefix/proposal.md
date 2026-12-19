# Proposal: #10722

## Why
Some issues need no code and no test, such as a decision, a person-only step or a check of a live system. They carry a Conventional Commit prefix, so Planning and Implementation treat them as build items and spend a model round for nothing.

## What Changes
- The title type `task` gives the label `type/task`.
- `Item.is_task` is the one predicate. The refine, stage, implement, split, resolve, alternatives, premise and inbox lanes and the stall check use it where they skip a tracker.
- Intake accepts the task scopes research, investigate, eval, decide and audit, and refuses any other task scope.
- CONTEXT.md and docs/roadmap/intake.md define the term.

## Capabilities
- Roadmap title labels and lane selection.

## Impact
Items with the label `type/task` get no plan, no refine round and no build job. Access rules of task runs are in #10723.

## Feasibility
The code read `CONST_ROADMAP_COMMIT_TYPE_LABELS` and each `is_tracker` skip; one predicate covers the lane selectors.

## Existing Tool Considered
No open tool covers the roadmap lanes of this project. The change reuses the label and tracker-skip mechanisms.
