# Design: #6011

## Pure predicate `review_due`
`review_due(state: WatchState) -> bool` returns `True` when:
1. No live unit is active (`not state.has_live_unit`),
2. The PR is from the bot (`state.bot`),
3. The checks verdict is `PRVerdict.READY` (open, mergeable, passing checks, zero unresolved threads),
4. Either the PR is ready (`not state.draft`) or it is a repaired draft (`state.fix_checks_result == FixChecksResult.REPAIRED.value`),
5. The PR carries no `VERDICT_LABEL_NAMES` label (such as `verdict/mergeable` or `verdict/fix-implementation`),
6. `state.review_head` does not equal `state.head_sha` (unless empty).

## Watch-row integration
- `due_steps(state)` stays unchanged (green bot PRs with no verdict still yield `(DueStep.READY,)`).
- `watch_row._review_head` extracts the judged head SHA from `<pull>:<head>:<text_hash>` in `ReviewRecordKey.KEY`.
- `watch_row._evaluate_pull` appends `pr_number` to `ctx.review_due` when `review_due(state)` holds, and `watch_round` returns `WatchRoundResult(..., review_due=tuple(ctx.review_due))`.
