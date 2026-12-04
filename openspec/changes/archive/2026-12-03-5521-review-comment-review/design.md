# Design

## Decisions

- **Post the verdict as a COMMENT review, with `commit_id` set to the judged head.**: A review is the form that #5521 names, it shows on the files view of the head, and the step already read the head again before it writes (`write_verdict`).
- **Give `review_pull` no event argument.**: The method sets `event` to `COMMENT`, so no caller can send `APPROVE`. Only a person merges (`CONTEXT.md`).
- **Keep the other comments of the step as issue comments.**: The cap, the wait on CI infrastructure, the shared branch and the link of a discard are notes for a person or an agent, not the verdict, and the jobs read comments of the issue.
- **Find the review of a head by a marker in its body.**: `list_pull_reviews` gives the reviews with their body and author, and the step skips the write when a review of the session login holds the marker of the head. A call that ended after the review and before the record then makes no second review.
- **Match a criterion by its text.**: `acceptance_criteria` gives each criterion on one line. A criterion is mapped when its text, with white space folded and case ignored, is in a file of the diff under `openspec/` that ends in `.md` or under `tests/` that ends in `.py`. The plan quotes each criterion in its `## Criteria` section, and a spec requirement or a test that names a criterion quotes it too.
- **Read only the files of the diff.**: A file that the diff does not change cannot show that this pull request delivers the criterion. The read caps at 40 files of the diff and names the cap in the evidence when it applies.
- **Check only a delivery.**: A plan pull request holds no code, and the stage job checks its `## Criteria`.
- **Give needs fix with the existing due fix of a delivery.**: `_fix_of(facts, None)` is the fix that the open work rules give, so the mode `on` sends the pull request back as it does for an incomplete change.

## Rejected alternatives

- **Ask the model to judge each criterion.**: A model verdict is not repeatable and cannot show which criterion has no change. The facts decide before the model (`roadmap-pr-review`, first requirement).
- **Post the verdict as `APPROVE`.**: An approval would make the bot a merge gate, and GitHub refuses it for the author of the pull request.
- **Update one review in place.**: `PUT /pulls/{n}/reviews/{id}` changes the body of a review, but a review of an older head stays a fact of that head, so each judged head gets its own review.
- **Move the other comments of the step to reviews.**: `src/devops_cli/roadmap/steps/review.py` posts them with `post` on the keyed marker, and the jobs read them from the issue comments. A review would break that read.
- **Add a fuzzy match of the criterion text.**: A fuzzy match is a second heuristic, and the shadow mode shows first how often the exact text misses.
