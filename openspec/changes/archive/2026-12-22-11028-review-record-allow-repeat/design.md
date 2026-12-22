# Design

## Decisions
Set `allow_repeat=True` on the `JobComment` in `record_pr_review`. The state key `<normalized_head>:<lens.value>` already includes the head SHA, and `_find_state_comment` deduplicates repeated writes for the same head and lens before the repeat guard runs.

## Rejected alternatives
- Change `comment_repeat.fingerprint` to keep hex identifiers: changes shared deduplication behavior for every job comment and can permit unwanted repeated comments.
- Append the head SHA to `--command` strings: alters recorded commands and does not fix review record identity.
