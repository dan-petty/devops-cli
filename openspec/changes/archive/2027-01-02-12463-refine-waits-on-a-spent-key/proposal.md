# Proposal: Hold refine for the wait of the class after a refused or spent key

## Why

When the provider refuses the key or the account has no credit, the Service starts the refine unit of the same item again in each round (#12463). On 2027-01-02, refine of #12459 (P2) ended with `class=spend_limit` five times from 12:49 to 13:28 UTC, about every 10 minutes. The wait of the class is 1 hour. Each try made one model call that the provider still accepted, so each try used a part of the last credit.

The spec `roadmap-refine/writes` already requires the record: "When the model call of an item fails, refine SHALL record `refine.failed_at`". The code made an exception for refused credentials and wrote nothing. This was correct while the refine row made the model calls, because the row failed and `FailureLedger` suspended it. Since #4568 the row only creates one Workflow for each item, and it succeeds.

## What Changes

- `RefineWriter.refuse_key` and `RefineWriter.finish_item` are deleted. The round in one process and the phase `publish` send a refused key through `RefineWriter.settle`, as each other failed call, and then raise the error as before.
- The record of the item thus holds `refine.failed_at`, `refine.failed_step` and `refine.failed_class`, and the selection holds the item for the wait of the class: 1 hour, or 5 minutes for a P0 or P1 item.
- `docs/roadmap/refine.md` names the case, and the spec has a scenario for it.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-refine/writes`: the requirement of the failed model call has a scenario for a refused or spent key.

## Impact

- After a person corrects the key or adds credit, a P2 item waits for the rest of its hour. `devops roadmap refine --item <n>` overrules the wait.
- The alternatives check has its own handling of a refused key and is not part of this change.

## Feasibility

**Premise verdict:** holds

- The record of #12459 held no `refine.failed_at` after the five failures, and the result lines in Loki show the times.
- The new test fails on `origin/main`: 59 minutes after the failure, the round asks the model again.

## Existing Tool Considered

The marks, the wait table and the step `retry` exist (#4061). The change deletes code and adds no tool.
