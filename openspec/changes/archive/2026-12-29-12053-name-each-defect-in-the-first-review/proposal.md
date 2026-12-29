# Proposal: #12053

## Why

#12053: the review of a delivery names the defects of one head in different rounds. Of the 116 Service pull requests of 2026-12-24 to 2026-12-28 with a review, 54 needed more than one round, and 33 needed three or more. The prompt of the reviewer of defects asks for a verdict with at least one place, so a defect of the first head is often named only in a later round.

## What Changes

- The prompt `roadmap_review_delivery.md` asks for each defect that needs a fix before the merge.
- One reply holds the defects of the two runs of the reviewer of defects: the strongest verdict, and the reasons and the places of each run that asks for a fix.
- The two runs and the confirm run are the change `12052-review-a-delivery-with-the-clone`. The two issues change the same prompt and the same module, so one pull request closes both.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-pr-review`: one added requirement for the one reply of the two runs.

## Impact

Affected code: `_joined` in `src/devops_cli/roadmap/steps/review_confirm.py` and the prompt `src/devops_cli/ai/tasks/roadmap_review_delivery.md`. No new setting, dependency or manifest.

## Feasibility

**Premise verdict:** holds

- `roadmap_review_defects.md` asks for a verdict with at least one place, and not for each defect.
- In the trial of the change `12052-review-a-delivery-with-the-clone`, a prompt that asks for each defect found 4.0 and not 3.5 of 16 defects in one run with read tools, and two runs found 5.3.

## Existing Tool Considered

The change adds no tool. The proposal of `12052-review-a-delivery-with-the-clone` names the open tool nearest to the need and the cost.
