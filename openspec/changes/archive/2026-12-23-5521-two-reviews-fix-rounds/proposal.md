# Proposal: two independent reviews and fix rounds for each pull request of the Service

## Why

#5521 asks for a review of each pull request of the Service. The step `review` exists, but it runs in mode `plan`: it logs its verdict and posts nothing. It also runs after the ready mark, asks one model, and starts no fix for a finding. The owner decided on 2026-12-23 that each pull request of the Service gets two independent reviews with posted comments, and fix rounds when a review finds a defect.

## What Changes

- The step asks two reviewers. One checks the change against the issue and the plan. The other looks for defects, with another model. Neither sees the other. Each one posts its own COMMENT review.
- The watch row starts the reviews on a green draft, before the ready mark. In mode `on`, only a head that passed gets the ready mark.
- When a review asks for a fix, the watch row starts a fix-checks Job with the findings. The new head gets new reviews.
- After 3 failed rounds, or a fix that changes nothing, the item stops and goes to the inbox of the owner.
- The rule that needs the full text of each acceptance criterion in the diff is gone. The first reviewer gets the list as data.
- `roadmap.review.mode` is `on` in the ConfigMap.

The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-pr-review`: two reviewers, two COMMENT reviews, failed rounds, and no rule on the text of a criterion.
- `roadmap-watch-row`: the reviews decide the ready mark, and a draft gets its reviews.
- `roadmap-fix-checks`: a round that repairs the findings of the reviews.

## Impact

The owner sees two reviews on each pull request of the Service, and gets a ready pull request only after two clean reviews. A pull request waits longer for its ready mark. Each reviewed head costs two model calls, and each fix round costs one agent run. The approval stays with a person: the App writes the pull requests, and GitHub lets no author approve its own pull request.

## Feasibility

- The step, its Job, its COMMENT writer and the fix-checks Job exist (`src/devops_cli/roadmap/steps/review.py`, `review_row.py`, `steps/fix_checks_phases.py`).
- `devops gh api` on 2026-12-23: none of the latest 200 pull requests of the Service has a review.
- The result lines of the 14 days to 2026-12-23 give 23 needs fix verdicts of a rule for deliveries. Of the 8 that were read, 7 came from the rule on the text of a criterion. Three of those deliveries (#11013, #11016, #11041) changed tests and merged.

## Existing Tool Considered

`devops roadmap step review` and `devops roadmap step fix-checks` cover the need, and this change connects them. The GitHub pull request reviews API posts the reviews. A hosted review bot was not taken: it does not read the plan and the record of the item, and it cannot start the fix Job.
