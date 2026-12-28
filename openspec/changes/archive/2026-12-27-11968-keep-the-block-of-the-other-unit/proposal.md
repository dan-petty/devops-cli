# Proposal: Keep the block of the other unit in a body write

## Why

The refine unit and the alternatives unit of one item can run at the same time. Each unit reads the body, makes a new body from it, and writes the whole body later. When the other unit writes its block between the read and the write, the second write takes that block away and reports nothing (#11968).

On #11957, the alternatives unit wrote its block and its record at 21:33:53, and refine wrote the older body with its wait section at 21:33:55. The record then held a verdict, but the body held no block. Refine reads that as no check and waits for one. The selection of the check reads the record, sees a current check, and takes the item again only after `roadmap.alternatives.recheck_days` (30 days). So no job worked on the item.

## What Changes

- **The store refuses the write.** `set_marks` and `set_field(s)` with a `body` compare two texts: the one that the issue holds now, and the one of the Item. A difference raises `RoadmapItemChangedError` before any `PATCH`. A write of marks with no body works as before.
- **Refine and the check handle the refusal.** The unit checks in with the result `changed` and takes its attempt back. It posts no comment and logs one line. The next round reads the item again.
- **A finished check keeps the section of refine.** Refine can write its section while the model of the check works. Then the check puts its block in the body that the issue holds now, so the paid result is written.
- **A lost edit stays an error.** The store finds an edit of a person that its own `PATCH` replaced (#9783). That error is now `RoadmapEditLostError`, and the check does not report it as a skipped item.
- **An item whose block is gone is due.** When the record holds a verdict and the body holds no block, the selection takes the item. Each written check puts the block back, so it takes the item one time.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-record-repair`: the store refuses a new body made from an older text, and a lost edit has an error of its own.
- `roadmap-refine/writes`: a refused write leaves at most the check-in on the item.
- `roadmap-alternatives/comment`: a check writes its block into the body that the issue holds.
- `roadmap-alternatives/selection`: a verdict with no block makes the check due.
- `roadmap-checkout-recovery`: a refused end write frees the unit.
- `roadmap-job-grades`: the result `changed` takes the attempt of the check-out back.

## Impact

- `src/devops_cli/roadmap/`: `stores/store.py`, `stores/github_store.py`, `checkout.py`, `refine/refine.py`, `alternatives.py`, `alternatives_phases.py` and `alternatives_due.py`.
- `src/devops_cli/exceptions/roadmap.py` and the catalog `docs/ERRORS.md`: the new error `ROADMAP_EDIT_LOST`.
- The other jobs write no body with an Item, so nothing changes for stage, implement, resolve, split and intake. Consolidate, repair, the task update and onboarding write with `write_issue_body`, which has no Item to compare with. Repair, the task update and onboarding read the body directly before the write. Consolidate reads the bodies of the other members between its read and its write.
- The finding issues of docs-audit, `grade-check`, `infra drift` and `infra-apply` replace the whole body outside the store. This change does not cover them.
- No new request, no new setting and no new metric.

## Feasibility

**Premise verdict:** holds

- The issue history of #11957 and the log of the Service show the two writes 2 seconds apart. The edit of refine removes the block.
- Three tests replay the order of the writes. On `main` they fail: the block or the section is gone.
- Of the open issues of the repository, 2 had a verdict and no block: #11957 and #11901.

## Existing Tool Considered

The REST API of GitHub has no conditional write of an issue. The store already compares the fields that it read (`require_unchanged`) and reads the edits after a write. This change adds the same comparison for the text.
