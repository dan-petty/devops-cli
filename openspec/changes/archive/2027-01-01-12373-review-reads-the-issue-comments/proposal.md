# Proposal

## Why

Issue #12373: a person corrects an issue or a plan in a comment on the issue. The implement Job reads that comment, and the two reviewers of the pull request do not. So a review can say "Mergeable" for work that ignores the correction.

This occurred on #12366. A comment on #12277 named three corrections for the head 4b62a064 at 03:01 UTC on 2027-01-01. At 03:14 UTC the two reviews of the same head said "Mergeable". The review Job started at 03:00:52 UTC, so it can have read the issue before the comment. But no review read a comment, whatever its time.

## What Changes

- The case of the two reviewers holds the comments of persons with write access on the issue, oldest first. When the text is too long, the newest comments that fit stay whole.
- The case holds no comment of the Service and no comment of another account.
- The prompt of the reviewer of the issue says that work which ignores a correction needs a fix. The prompts of the reviewer of defects and of the confirm runs name the new key.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-pr-review`: the new requirement "The reviewers get the comments of persons on the issue".

## Impact

- `src/devops_cli/roadmap/steps/review_facts.py`, `review_judge.py`, `review_phases.py` and `review.py`.
- Six prompt files `src/devops_cli/ai/tasks/roadmap_review_*.md`.
- A request gets at most 8,000 tokens more. A request for an issue with no such comment is the same as before.
- A comment that a person writes after the review of a head starts no second review of that head. This change does not add that.
- The plan review in the stage Job and `devops roadmap eval review` build a case with no comments, as before.

## Feasibility

**Premise verdict:** holds

- `read_case` gave the reviewers the title and the body of the issue only.
- The new tests fail without the change, because the case has no comments.
- A trial with the model of the task `review` used the real head 4b62a064 of #12366, its issue and its plan. With the comment in the request, 3 of 3 calls said `needs_fix` and named the three corrections. With no comment, 2 of 2 calls said `mergeable`.

## Existing Tool Considered

`held_comments` and `fit_comments` of `src/devops_cli/roadmap/item_comments.py` select, mask and cut the comments for the implement Job. The review uses the same functions. No new tool is necessary.
