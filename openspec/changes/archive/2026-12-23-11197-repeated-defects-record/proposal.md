# Proposal: #11197

## Why
`_merge_record` in `src/devops_cli/github/review_records.py` treats a record as unchanged when any record in the shared comment matches `(lens, verdict, commands)`. When `qa` records `defects`, `auditor` records `clean`, and `qa` repeats `defects`, the writer skips the edit and leaves `auditor`'s `clean` record as the newest entry. `_judge_defects` then reports `clear` even though the latest review found a defect.

## What Changes
- Change `_merge_record` so an equal record is unchanged only when it is already `held[0]` (the newest record of the comment).
- When an equal record is older than `held[0]`, move it to the front as the newest record so GitHub updates the comment's `updated_at` and the previous newest record retains its prior timestamp.
- Add a regression test reproducing `qa:defects` → `auditor:clean` → `qa:defects` → `qa:defects` → `qa:clean` and update `test_two_lenses_on_one_head_share_one_comment` to assert back-to-back idempotency.

## Capabilities
- Modified: `pr-review-records` — clarify that a repeat is skipped only when it matches the newest record of the comment.

## Impact
- `devops pr review-record` now accurately reopens defects when a lens repeats a `defects` verdict after another lens recorded `clean`.
- Back-to-back identical writes remain idempotent.

## Feasibility
Reproduced with `tests/github/test_review_records.py::test_a_repeated_defects_record_after_another_lens_becomes_newest_and_reopens`, which failed with `AssertionError: assert False is True` on the repeated `qa:defects` write before the fix.

## Existing Tool Considered
Not applicable; small bug fix in the existing `_merge_record` function.
