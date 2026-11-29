# Design: Comment when watch row leaves a green draft

## Context

Issue #7223 adds visible pull-request feedback when the `watch` row skips marking a green plan draft ready because `draft_readiness` returns a non-`READY` answer.

## Decisions

1. **Use one marker with no per-head key (`<!-- devops roadmap draft_readiness -->`)**:
   - Chosen: Pass marker `<!-- devops roadmap draft_readiness -->` and `key=None` to `post(Target(ctx.repo, pull, client=client), ...)`, guarding against repeat work with `entry.ready_head == head`. A new head edits the single marked comment in place.
   - Rejected: Encoding the head SHA in the marker key (creates multiple comments across heads) or deleting and reposting (extra writes).
2. **Include answer, reason, and next step in `MESSAGES.roadmap.watch_draft_readiness_comment`**:
   - Chosen: Format `readiness.answer.value`, `readiness.reason`, and a next-step line (`devops pr check-readiness {number} --repo {repo}`) in one message catalog template.
   - Rejected: Omitting either the readiness diagnosis or next step (leaves reviewers without full context or remediation command).
