# Proposal: #11028

## Why
`devops pr review-record` refuses to post a new head-bound review record when the pull request head SHA changes and the lens, verdict, and `--command` strings match an earlier record within 7 days. The repeat guard replaces 7+ character hex identifiers with `<id>`, so the old and new fingerprints collide. `devops pr merge-check` then treats the earlier record as stale and fails `review_lenses`.

## What Changes
- Set `allow_repeat=True` on the `JobComment` built by `record_pr_review` in `src/devops_cli/github/review_records.py`.
- Add a regression test in `tests/github/test_review_records.py` for `<sha1>` to `<sha2>` with identical verdict, lens, and commands, plus same-head idempotency.

## Capabilities
- `pr-review-records`: post a new head-bound review record even when an earlier head shares the same verdict, lens, and commands.

## Impact
Only `CommentJob.PR_REVIEW_RECORD` writes change. `_find_state_comment` keyed by `<normalized_head>:<lens.value>` continues to keep repeated writes for the same head and lens idempotent.

## Feasibility
Confirmed in `src/devops_cli/github/review_records.py:178-190`, `src/devops_cli/roadmap/stores/job_comments.py:151-154`, and reproduced by `test_record_pr_review_posts_new_head_with_identical_verdict_lens_and_commands` returning `(True, False, False)` before the fix.

## Existing Tool Considered
None. This fixes a fingerprint collision in the repository's own comment-deduplication code by setting an existing flag (`allow_repeat=True`). Estimated cost: about 2,000 tokens and 10 minutes.
